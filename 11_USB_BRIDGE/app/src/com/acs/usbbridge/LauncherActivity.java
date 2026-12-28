package com.acs.usbbridge;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.Bundle;
import android.util.Log;
import android.widget.TextView;

/**
 * Tap-to-start entry point (mirrors the Springtide BLE bridge launcher).
 * Picks the target USB device (WCH VID 0x1A86, else any CDC-ACM device),
 * requests USB permission via the system dialog if it is missing, then
 * starts the foreground service and finishes. The start is wrapped so a
 * platform refusal shows on screen and logs instead of crashing.
 * If no device is plugged in, the service still starts and waits.
 */
@SuppressWarnings("deprecation")
public class LauncherActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView tv = new TextView(this);
        tv.setPadding(32, 64, 32, 64);
        tv.setText("ACS USB Bridge starting...");
        setContentView(tv);
        try {
            UsbManager mgr = (UsbManager) getSystemService(Context.USB_SERVICE);
            UsbDevice dev = null;
            Intent intent = getIntent();
            if (intent != null && UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(intent.getAction())) {
                dev = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            }
            if (dev == null && mgr != null) dev = BridgeService.pickDevice(mgr);
            if (dev != null && mgr != null && !mgr.hasPermission(dev)) {
                // System permission dialog (not a runtime permission). The
                // service also registers for the result and opens on grant.
                BridgeService.requestPerm(this, mgr, dev);
            }
            startForegroundService(new Intent(this, BridgeService.class));
        } catch (Exception e) {
            Log.e(BridgeService.TAG, "launcher start failed", e);
            tv.setText("ACS USB Bridge start failed:\n" + e);
            return;
        }
        finish();
    }
}
