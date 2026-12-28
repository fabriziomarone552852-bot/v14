package com.smartagenda.app;

import android.content.res.Configuration;
import android.graphics.Color;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import androidx.activity.EdgeToEdge;
import androidx.activity.SystemBarStyle;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    private int lastGestureLeftDp = -1;
    private int lastGestureRightDp = -1;
    private View gestureInsetObserverView;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        // Abilita edge-to-edge coerente su Android 10-16 con barre trasparenti e icone scure leggibili su tema chiaro.
        // Su WebView < 140 Capacitor SystemBars fa automaticamente fallback al padding nativo (0 doppio margine).
        EdgeToEdge.enable(
            this,
            SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
        );
        registerPlugin(TailscalePlugin.class);
        registerPlugin(GoogleAuthNativePlugin.class);
        super.onCreate(savedInstanceState);

        // IMPORTANTE: NON registrare mai ViewCompat.setOnApplyWindowInsetsListener sul decorView,
        // altrimenti si sovrascrive il listener del plugin built-in SystemBars di Capacitor 8.
        // Usiamo invece una vista sentinella 0x0 dentro android.R.id.content per leggere gli inset
        // dei gesti laterali (systemGestures) senza toccare né consumare gli inset delle barre di sistema/IME.
        attachGestureInsetObserver();
    }

    private void attachGestureInsetObserver() {
        final ViewGroup contentRoot = findViewById(android.R.id.content);
        if (contentRoot == null) {
            return;
        }
        if (gestureInsetObserverView != null) {
            return;
        }

        final View observer = new View(this);
        observer.setVisibility(View.INVISIBLE);
        observer.setClickable(false);
        observer.setFocusable(false);
        observer.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        contentRoot.addView(observer, new ViewGroup.LayoutParams(0, 0));
        gestureInsetObserverView = observer;

        ViewCompat.setOnApplyWindowInsetsListener(observer, (view, windowInsets) -> {
            final WindowInsetsCompat rootInsets = ViewCompat.getRootWindowInsets(getWindow().getDecorView());
            updateSystemGestureInsets(rootInsets != null ? rootInsets : windowInsets);
            return windowInsets;
        });
        ViewCompat.requestApplyInsets(observer);
    }

    @Override
    public void onResume() {
        super.onResume();
        refreshSystemGestureInsetsFromWindow();
        pushGestureInsetsToWebView();
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        refreshSystemGestureInsetsFromWindow();
        if (gestureInsetObserverView != null) {
            ViewCompat.requestApplyInsets(gestureInsetObserverView);
        }
    }

    private void refreshSystemGestureInsetsFromWindow() {
        final View decorView = getWindow().getDecorView();
        final WindowInsetsCompat rootInsets = ViewCompat.getRootWindowInsets(decorView);
        if (rootInsets != null) {
            updateSystemGestureInsets(rootInsets);
        } else if (gestureInsetObserverView != null) {
            ViewCompat.requestApplyInsets(gestureInsetObserverView);
        }
    }

    private void updateSystemGestureInsets(WindowInsetsCompat windowInsets) {
        Insets gestureInsets = windowInsets.getInsets(WindowInsetsCompat.Type.systemGestures());
        float density = getResources().getDisplayMetrics().density;
        if (density <= 0f) {
            density = 1f;
        }
        int leftDp = Math.max(0, Math.round(gestureInsets.left / density));
        int rightDp = Math.max(0, Math.round(gestureInsets.right / density));
        lastGestureLeftDp = leftDp;
        lastGestureRightDp = rightDp;
        pushGestureInsetsToWebView();
    }

    private void pushGestureInsetsToWebView() {
        if (lastGestureLeftDp < 0 || lastGestureRightDp < 0) {
            return;
        }
        if (getBridge() == null) {
            return;
        }
        final WebView webView = getBridge().getWebView();
        if (webView == null) {
            return;
        }
        final int left = lastGestureLeftDp;
        final int right = lastGestureRightDp;
        final String script =
            "(function(){"
                + "var data={left:" + left + ",right:" + right + ",source:'android'};"
                + "window.__VITA_SYSTEM_GESTURE_INSETS__=data;"
                + "if(document&&document.documentElement){"
                + "document.documentElement.style.setProperty('--vita-gesture-inset-left','" + left + "px');"
                + "document.documentElement.style.setProperty('--vita-gesture-inset-right','" + right + "px');"
                + "}"
                + "try{window.dispatchEvent(new CustomEvent('vita-gesture-insets-changed',{detail:data}));}catch(_e){}"
                + "})();";

        webView.post(() -> webView.evaluateJavascript(script, null));
        // Secondo push leggero per il cold-start se il bundle JS completa l'idratazione dopo il primo inset
        webView.postDelayed(() -> webView.evaluateJavascript(script, null), 600);
    }
}
