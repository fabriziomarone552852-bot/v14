#!/usr/bin/env python3
"""
Scansione automatica anti-segreti per Vita (pre-commit Git / VS Code e check pre-build).

Modalita' d'uso:
  1) Pre-commit automatico (veloce, <0.2s, blocca commit con segreti o file vietati in staging):
       python scripts/scan_secrets.py --staged
  2) Scansione completa di tutti i file tracciati da Git (obbligatoria prima di "PRONTO PER LA BUILD"):
       python scripts/scan_secrets.py --all-tracked

Garanzia di sicurezza:
  - NON stampa MAI il valore del segreto trovato (lo maschera sempre con `***`),
    cosi' nemmeno l'Output Git di VS Code o del terminale registra credenziali in chiaro.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]

# Nessuna eccezione legacy residua (bonifica completata con git rm --cached + INFRA-008 v15.9.15).
LEGACY_TRACKED_ALLOWLIST: frozenset[str] = frozenset()

# File pubblici di configurazione client Android (non e' una chiave privata server)
GOOGLE_SERVICES_CLIENT_JSON = "frontend/android/app/google-services.json"

FORBIDDEN_FILE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("File ambiente .env reale (ammesso solo *.example)", re.compile(r"(?:^|/)\.env(?:\..+)?$", re.IGNORECASE)),
    ("Credenziali firma Android (keystore.properties)", re.compile(r"(?:^|/)keystore\.properties$", re.IGNORECASE)),
    ("Keystore / Certificato privato (*.keystore, *.jks, *.p12, *.pem)", re.compile(r"\.(?:keystore|jks|p12|pem)$", re.IGNORECASE)),
    ("Dump database (*.dump) e archivi cifrati (*.age)", re.compile(r"\.(?:dump|age)$", re.IGNORECASE)),
    ("Configurazione rclone (rclone.conf)", re.compile(r"(?:^|/)rclone\.conf$", re.IGNORECASE)),
    ("Cartella backups/", re.compile(r"^backups/", re.IGNORECASE)),
    (
        "Credenziali JSON private (Firebase / Google OAuth)",
        re.compile(
            r"(?:^|/)(?:firebase-service-account\.json|.*firebase-adminsdk.*\.json|client_secret.*\.json|credentials\.json|token\.json)$",
            re.IGNORECASE,
        ),
    ),
)

PLACEHOLDER_TOKENS: tuple[str, ...] = (
    "change_me",
    "your_",
    "la_tua_",
    "example",
    "placeholder",
    "***",
    "xxx",
    "finto",
    "dummy",
    "disabled_qnap",
    "qnap_dismesso",
    "dev-only-insecure",
    "super_secret_should_never_leak",
)

DB_URL_RE = re.compile(
    r"(?:postgresql(?:\+psycopg|\+psycopg2)?|mysql|mariadb|redis|mongodb(?:\+srv)?)://([^:\s'\"`]+):([^@\s'\"`]+)@([^\s'\"`]+)"
)

HIGH_CONFIDENCE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Google OAuth Client Secret (GOCSPX-...)", re.compile(r"\b(GOCSPX-[A-Za-z0-9_\-]{18,})\b")),
    ("Google API Key (AIzaSy...)", re.compile(r"\b(AIzaSy[A-Za-z0-9_\-]{30,})\b")),
    ("Chiave Privata PEM", re.compile(r"(-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)")),
    ("Chiave Privata age (AGE-SECRET-KEY-1...)", re.compile(r"\b(AGE-SECRET-KEY-1[A-Z0-9]{40,})\b")),
    ("Token JWT / Bearer hardcoded (eyJhbGci...)", re.compile(r"\b(eyJhbGciOiJIUzI1NiJ9\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,})\b")),
    ("Token GitHub / AWS / Stripe / Slack", re.compile(r"\b(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|sk_live_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9\-]{20,})\b")),
    ("Password in chiaro su sshpass -p", re.compile(r"sshpass\s+-p\s+['\"]?([^$\s'\"]\S+)['\"]?")),
    ("Password Android Keystore hardcoded", re.compile(r"\b(?:storePassword|keyPassword)\s+['\"]([^$'\"{}]+)['\"]")),
)

SENSITIVE_VAR_ASSIGN_RE = re.compile(
    r"^\s*(?:-\s*)?(?:export\s+)?"
    r"(SECRET_KEY|TIME_CAPSULE_ENCRYPTION_KEY|POSTGRES_PASSWORD|PG_PASSWORD|PGPASSWORD|NAS_PASSWORD|NAS_PASS|"
    r"TMDB_API_KEY|TMDB_READ_ACCESS_TOKEN|BIG_BOOK_API_KEY|GOOGLE_BOOKS_API_KEY|GOOGLE_CLIENT_SECRET|"
    r"storePassword|keyPassword)"
    r"\s*[:=]\s*(['\"]?)([^\r\n#]+)\2\s*$"
)


@dataclass(frozen=True)
class SecretFinding:
    file_path: str
    line_no: int
    rule: str
    redacted_preview: str


def _is_example_or_test_file(rel_path: str) -> bool:
    name = Path(rel_path).name.lower()
    if name.endswith(".example"):
        return True
    if name.startswith("test_") or name.endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx")):
        return True
    return False


def _is_safe_value(raw_val: str) -> bool:
    val = raw_val.strip().strip("'\"")
    if not val or len(val) < 4:
        return True
    # Riferimenti a variabili d'ambiente / template (${VAR}, $VAR, {python_fstring}, %(param)s)
    if val.startswith(("${", "$", "{", "%(")) or "${" in val or "os.environ" in val or "settings." in val:
        return True
    # Chiamate funzione Python / espressioni codice (es. _single_quote_dotenv(...), quote(...), None)
    if any(tok in val for tok in ("_single_quote_dotenv(", "getpass(", "input(", "None", "null")):
        return True
    low = val.lower()
    if any(tok in low for tok in PLACEHOLDER_TOKENS):
        return True
    if set(low) <= {"a"} or set(low) <= {"b"} or set(low) <= {"0"} or set(low) <= {"*"}:
        return True
    return False


def _redact_line(line: str, secret: str) -> str:
    cleaned = line.strip()
    if secret and secret in cleaned:
        cleaned = cleaned.replace(secret, "***")
    if len(cleaned) > 110:
        cleaned = cleaned[:107] + "..."
    return cleaned


def check_forbidden_path(rel_path: str) -> SecretFinding | None:
    norm = rel_path.replace("\\", "/")
    if norm.lower().endswith(".example"):
        return None
    for rule_name, pat in FORBIDDEN_FILE_PATTERNS:
        if pat.search(norm):
            return SecretFinding(
                file_path=norm,
                line_no=0,
                rule=f"File vietato in Git: {rule_name}",
                redacted_preview=norm,
            )
    return None


def scan_line(rel_path: str, line_no: int, line: str) -> list[SecretFinding]:
    norm = rel_path.replace("\\", "/")
    if _is_example_or_test_file(norm):
        return []

    hits: list[SecretFinding] = []
    for m in DB_URL_RE.finditer(line):
        pwd = m.group(2)
        if not _is_safe_value(pwd):
            hits.append(
                SecretFinding(
                    file_path=norm,
                    line_no=line_no,
                    rule="Password hardcoded in URL Database",
                    redacted_preview=_redact_line(line, pwd),
                )
            )

    for rule_name, pat in HIGH_CONFIDENCE_PATTERNS:
        if rule_name.startswith("Google API Key") and norm == GOOGLE_SERVICES_CLIENT_JSON:
            continue
        for m in pat.finditer(line):
            secret = m.group(1)
            if not _is_safe_value(secret):
                hits.append(
                    SecretFinding(
                        file_path=norm,
                        line_no=line_no,
                        rule=rule_name,
                        redacted_preview=_redact_line(line, secret),
                    )
                )

    m_var = SENSITIVE_VAR_ASSIGN_RE.match(line)
    if m_var:
        var_name, raw_val = m_var.group(1), m_var.group(3).strip().strip("'\"")
        if not _is_safe_value(raw_val):
            hits.append(
                SecretFinding(
                    file_path=norm,
                    line_no=line_no,
                    rule=f"Valore segreto hardcoded per {var_name}",
                    redacted_preview=f"{var_name}=***",
                )
            )

    return hits


def scan_staged() -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    status_proc = subprocess.run(
        ["git", "diff", "--cached", "--name-status", "--diff-filter=ACMR"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    for raw in status_proc.stdout.splitlines():
        parts = raw.split("\t")
        if len(parts) >= 2:
            rel_path = parts[-1].strip()
            fp_hit = check_forbidden_path(rel_path)
            if fp_hit:
                findings.append(fp_hit)

    diff_proc = subprocess.run(
        ["git", "diff", "--cached", "-U0", "--no-color", "--diff-filter=ACMR"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    cur_file = ""
    cur_line = 0
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    for raw in diff_proc.stdout.splitlines():
        if raw.startswith("+++ b/"):
            cur_file = raw[6:].strip()
            continue
        m_hunk = hunk_re.match(raw)
        if m_hunk:
            cur_line = int(m_hunk.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            if cur_file:
                findings.extend(scan_line(cur_file, cur_line, raw[1:]))
            cur_line += 1
    return findings


def scan_all_tracked(*, strict_legacy: bool = False) -> tuple[list[SecretFinding], list[SecretFinding]]:
    findings: list[SecretFinding] = []
    legacy_findings: list[SecretFinding] = []
    ls_proc = subprocess.run(
        ["git", "ls-files"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    binary_exts = {".png", ".jpg", ".jpeg", ".webp", ".ico", ".woff", ".woff2", ".gz", ".zip", ".pdf", ".docx"}
    for rel in ls_proc.stdout.splitlines():
        norm = rel.strip().replace("\\", "/")
        if not norm:
            continue
        is_legacy = norm in LEGACY_TRACKED_ALLOWLIST
        target_bucket = findings if (strict_legacy or not is_legacy) else legacy_findings

        fp_hit = check_forbidden_path(norm)
        if fp_hit:
            target_bucket.append(fp_hit)
            continue
        full_p = REPO_ROOT / norm
        if not full_p.is_file() or full_p.suffix.lower() in binary_exts:
            continue
        for idx, ln in enumerate(full_p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            target_bucket.extend(scan_line(norm, idx, ln))
    return findings, legacy_findings


def _print_block_report(findings: list[SecretFinding], *, mode_label: str) -> None:
    err = sys.stderr
    print("\n" + "=" * 76, file=err)
    print(f" [BLOCCO SICUREZZA SEGRETI] Commit/Build bloccato ({mode_label})!", file=err)
    print(f" Rilevati {len(findings)} segreti o file vietati (valori oscurati con ***):", file=err)
    print("=" * 76, file=err)
    for f in findings:
        loc = f"{f.file_path}:{f.line_no}" if f.line_no > 0 else f.file_path
        print(f"  - [{f.rule}] in {loc}", file=err)
        print(f"      Estratto: {f.redacted_preview}", file=err)
    print("-" * 76, file=err)
    print(" Come risolvere:", file=err)
    print("  1. Sposta password/token/chiavi in un file .env ignorato o in /opt/vita/.env.", file=err)
    print("  2. Nei file tracciati usa solo ${NOME_VARIABILE} (e valori finti in .env.example).", file=err)
    print("  3. Togli il file dallo stage con: git restore --staged <percorso>", file=err)
    print("=" * 76 + "\n", file=err)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guardia anti-segreti Vita (pre-commit & pre-build).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true", help="Controlla solo le modifiche in staging (pre-commit).")
    group.add_argument("--all-tracked", action="store_true", help="Controlla tutti i file tracciati in Git.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Con --all-tracked, blocca (exit 1) anche i file storici preesistenti in LEGACY_TRACKED_ALLOWLIST / backups/.",
    )
    args = parser.parse_args(argv)

    if args.staged:
        findings = scan_staged()
        if findings:
            _print_block_report(findings, mode_label="pre-commit --staged")
            return 1
        return 0

    findings, legacy_findings = scan_all_tracked(strict_legacy=bool(args.strict))
    if findings:
        _print_block_report(findings, mode_label="--all-tracked --strict" if args.strict else "--all-tracked")
        return 1
    print("[Scan Segreti] OK: 0 nuovi segreti nei file tracciati da Git.")
    if legacy_findings:
        backups_cnt = sum(1 for lf in legacy_findings if lf.file_path.startswith("backups/"))
        other_legacy = [lf for lf in legacy_findings if not lf.file_path.startswith("backups/")]
        print(
            f"[Scan Segreti] Avviso legacy preesistenti (esclusi da exit 1 in LEGACY_TRACKED_ALLOWLIST / backups/ "
            f"finche' non sganciati con git rm --cached / INFRA-008 — usa --strict per bloccare anche questi):"
        )
        for lf in other_legacy:
            loc = f"{lf.file_path}:{lf.line_no}" if lf.line_no > 0 else lf.file_path
            print(f"  - [{lf.rule}] in {loc} -> {lf.redacted_preview}")
        if backups_cnt:
            print(f"  - [File vietato in Git: Cartella backups/] backups/* ({backups_cnt} file tracciati)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
