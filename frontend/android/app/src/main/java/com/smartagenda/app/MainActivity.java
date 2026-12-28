package com.smartagenda.app;

import android.os.Bundle;
import android.view.View;
import android.webkit.WebView;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    private int lastGestureLeftDp = -1;
    private int lastGestureRightDp = -1;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(TailscalePlugin.class);
        registerPlugin(GoogleAuthNativePlugin.class);
        super.onCreate(savedInstanceState);

        final View decorView = getWindow().getDecorView();
        ViewCompat.setOnApplyWindowInsetsListener(decorView, (view, windowInsets) -> {
            updateSystemGestureInsets(windowInsets);
            return ViewCompat.onApplyWindowInsets(view, windowInsets);
        });
        ViewCompat.requestApplyInsets(decorView);
    }

    @Override
    public void onResume() {
        super.onResume();
        final View decorView = getWindow().getDecorView();
        WindowInsetsCompat rootInsets = ViewCompat.getRootWindowInsets(decorView);
        if (rootInsets != null) {
            updateSystemGestureInsets(rootInsets);
        } else {
            ViewCompat.requestApplyInsets(decorView);
        }
        pushGestureInsetsToWebView();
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
