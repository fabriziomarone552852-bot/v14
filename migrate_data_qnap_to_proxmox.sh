#!/bin/bash
# ==========================================================================
#  [DISATTIVATO — MIGRAZIONE STORICA NOVEMBRE 2026 GIA' COMPLETATO]
#  Le credenziali hardcoded sono state rimosse (INFRA-003, v15.9.14).
#  NON eseguire questo script: i vecchi database sul NAS QNAP (192.168.11.20)
#  sono copie storiche dismesse (INFRA-002) e la produzione attiva e' su Proxmox.
# ==========================================================================
echo "❌ [BLOCCATO] Script storico di migrazione QNAP -> Proxmox disattivato (migrazione completata a Novembre 2026)."
echo "   Per il deploy ordinario su Proxmox usare: bash deploy_proxmox.sh"
exit 1
