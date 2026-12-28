package com.acs.usbbridge;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;

/**
 * ACS USB Bridge: USB CDC-ACM serial (WCH CH343 in a VXDIAG NANO pass-thru)
 * <-> TCP 127.0.0.1:35002. Dumb byte pipe, Springtide BLE bridge shape:
 * the TCP server starts only after USB is open; one client at a time;
 * on client disconnect USB stays open and the server re-listens; on USB
 * detach everything closes and the main loop waits for re-attach.
 * Logs under tag ACSUsbBridge. No protocol logic here.
 */
public class BridgeService extends Service {
    static final String TAG = "ACSUsbBridge";
    static final int PORT = 35002;
    static final int WCH_VENDOR_ID = 0x1A86;
    static final String ACTION_USB_PERMISSION = "com.acs.usbbridge.USB_PERMISSION";
    static final int DEFAULT_BAUD = 921600;
    static final String BAUD_FILE = "/storage/emulated/0/acs-usb-baud.txt";

    volatile boolean running = false;
    volatile boolean usbReady = false;
    volatile UsbDevice usbDevice;
    volatile UsbDeviceConnection usbConn;
    volatile UsbEndpoint epIn, epOut;
    Thread mainThread;

    static void log(String s) { Log.i(TAG, s); }
    static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } }

    /** Baud from /storage/emulated/0/acs-usb-baud.txt if it parses as a positive int, else DEFAULT_BAUD. */
    static int readBaud() {
        try {
            java.io.FileInputStream in = new java.io.FileInputStream(new java.io.File(BAUD_FILE));
            byte[] buf = new byte[32];
            int n = in.read(buf);
            in.close();
            if (n > 0) {
                int b = Integer.parseInt(new String(buf, 0, n, "US-ASCII").trim());
                if (b > 0) { log("baud from file: " + b); return b; }
            }
        } catch (Exception e) {
            log("baud file unusable (" + e + ") - default " + DEFAULT_BAUD);
        }
        return DEFAULT_BAUD;
    }

    /** WCH device first; otherwise any CDC-ACM device (comm or data class interface). */
    static UsbDevice pickDevice(UsbManager mgr) {
        UsbDevice fallback = null;
        for (UsbDevice d : mgr.getDeviceList().values()) {
            if (d.getVendorId() == WCH_VENDOR_ID) return d;
            if (fallback == null && isCdcAcm(d)) fallback = d;
        }
        return fallback;
    }

    static boolean isCdcAcm(UsbDevice d) {
        for (int i = 0; i < d.getInterfaceCount(); i++) {
            int c = d.getInterface(i).getInterfaceClass();
            if (c == UsbConstants.USB_CLASS_COMM || c == UsbConstants.USB_CLASS_CDC_DATA) return true;
        }
        return false;
    }

    static boolean isTarget(UsbDevice d) {
        return d != null && (d.getVendorId() == WCH_VENDOR_ID || isCdcAcm(d));
    }

    static void requestPerm(Context ctx, UsbManager mgr, UsbDevice dev) {
        Intent i = new Intent(ACTION_USB_PERMISSION);
        i.setPackage(ctx.getPackageName());
        PendingIntent pi = PendingIntent.getBroadcast(ctx, 0, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        log("requesting USB permission for " + dev.getDeviceName());
        mgr.requestPermission(dev, pi);
    }

    private final BroadcastReceiver permReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context ctx, Intent intent) {
            boolean granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false);
            UsbDevice dev = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            log("USB permission result: granted=" + granted + " device=" + (dev == null ? "?" : dev.getDeviceName()));
        }
    };

    private final BroadcastReceiver usbReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context ctx, Intent intent) {
            UsbDevice dev = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            if (dev == null) return;
            if (UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(intent.getAction())) {
                log("USB attached: " + dev.getDeviceName() + " vid=0x" + Integer.toHexString(dev.getVendorId()));
                if (isTarget(dev)) {
                    UsbManager mgr = (UsbManager) getSystemService(Context.USB_SERVICE);
                    if (mgr != null && !mgr.hasPermission(dev)) requestPerm(BridgeService.this, mgr, dev);
                }
            } else if (UsbManager.ACTION_USB_DEVICE_DETACHED.equals(intent.getAction())) {
                if (usbDevice != null && dev.getDeviceName().equals(usbDevice.getDeviceName())) {
                    log("USB detached (our device) - closing");
                    usbReady = false;
                    closeUsb();
                }
            }
        }
    };

    @Override
    public void onCreate() {
        super.onCreate();
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        NotificationChannel ch = new NotificationChannel("acsusb", "ACS USB Bridge", NotificationManager.IMPORTANCE_LOW);
        nm.createNotificationChannel(ch);
        Notification n = new Notification.Builder(this, "acsusb")
                .setContentTitle("ACS USB Bridge")
                .setContentText("USB->TCP bridge running")
                .setSmallIcon(android.R.drawable.stat_sys_upload)
                .setOngoing(true)
                .build();
        startForeground(43, n);
        registerReceivers();
    }

    private void registerReceivers() {
        IntentFilter perm = new IntentFilter(ACTION_USB_PERMISSION);
        IntentFilter usb = new IntentFilter();
        usb.addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED);
        usb.addAction(UsbManager.ACTION_USB_DEVICE_DETACHED);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(permReceiver, perm, Context.RECEIVER_EXPORTED);
            registerReceiver(usbReceiver, usb, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(permReceiver, perm);
            registerReceiver(usbReceiver, usb);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (mainThread == null || !mainThread.isAlive()) {
            running = true;
            mainThread = new Thread(this::mainLoop, "usb-bridge-main");
            mainThread.start();
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        usbReady = false;
        closeUsb();
        try { unregisterReceiver(permReceiver); } catch (Exception ignored) {}
        try { unregisterReceiver(usbReceiver); } catch (Exception ignored) {}
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    void mainLoop() {
        log("usb bridge main loop start");
        while (running) {
            try {
                if (openUsb()) serverLoop();
                else sleep(3000);
            } catch (Exception e) {
                log("cycle error: " + e);
                sleep(2000);
            }
            closeUsb();
        }
        log("usb bridge main loop end");
    }

    boolean openUsb() {
        UsbManager mgr = (UsbManager) getSystemService(Context.USB_SERVICE);
        if (mgr == null) { log("no UsbManager"); return false; }
        UsbDevice dev = pickDevice(mgr);
        if (dev == null) { log("no target USB device present - waiting"); return false; }
        if (!mgr.hasPermission(dev)) {
            requestPerm(this, mgr, dev);
            for (int i = 0; i < 20 && running && !mgr.hasPermission(dev); i++) sleep(1000);
            if (!mgr.hasPermission(dev)) { log("permission not granted yet"); return false; }
        }
        UsbDeviceConnection conn = mgr.openDevice(dev);
        if (conn == null) { log("openDevice returned null"); return false; }

        UsbInterface ctrl = null, data = null;
        for (int i = 0; i < dev.getInterfaceCount(); i++) {
            UsbInterface ifc = dev.getInterface(i);
            if (ifc.getInterfaceClass() == UsbConstants.USB_CLASS_COMM && ctrl == null) ctrl = ifc;
            if (ifc.getInterfaceClass() == UsbConstants.USB_CLASS_CDC_DATA && data == null) data = ifc;
        }
        UsbEndpoint in = null, out = null;
        UsbInterface bulkIface = null;
        if (data != null) {
            in = findBulk(data, UsbConstants.USB_DIR_IN);
            out = findBulk(data, UsbConstants.USB_DIR_OUT);
            if (in != null && out != null) bulkIface = data;
        }
        if (in == null || out == null) {
            // Fallback: some CH343 firmwares expose a single interface with bulk endpoints.
            for (int i = 0; i < dev.getInterfaceCount(); i++) {
                UsbInterface ifc = dev.getInterface(i);
                UsbEndpoint bi = findBulk(ifc, UsbConstants.USB_DIR_IN);
                UsbEndpoint bo = findBulk(ifc, UsbConstants.USB_DIR_OUT);
                if (bi != null && bo != null) {
                    in = bi; out = bo; bulkIface = ifc;
                    if (ctrl == null) ctrl = ifc;
                    log("single-interface fallback on interface " + ifc.getId());
                    break;
                }
            }
        }
        if (in == null || out == null) {
            log("no bulk IN/OUT endpoints found");
            conn.close();
            return false;
        }
        if (ctrl != null && !conn.claimInterface(ctrl, true)) log("claim control interface failed (continuing)");
        if (bulkIface != null && bulkIface != ctrl && !conn.claimInterface(bulkIface, true))
            log("claim data interface failed (continuing)");

        int ctrlIndex = (ctrl != null) ? ctrl.getId() : 0;
        // SET_LINE_CODING (0x20): baud 8N1, baud as LE uint32, stop 0, parity 0, bits 8
        int baud = readBaud();
        byte[] lineCoding = new byte[]{
                (byte) (baud & 0xFF), (byte) ((baud >> 8) & 0xFF),
                (byte) ((baud >> 16) & 0xFF), (byte) ((baud >> 24) & 0xFF),
                0, 0, 8};
        int r1 = conn.controlTransfer(0x21, 0x20, 0, ctrlIndex, lineCoding, lineCoding.length, 2000);
        log("SET_LINE_CODING " + baud + " 8N1 -> " + r1);
        // SET_CONTROL_LINE_STATE (0x22): DTR + RTS asserted
        int r2 = conn.controlTransfer(0x21, 0x22, 0x0003, ctrlIndex, null, 0, 2000);
        log("SET_CONTROL_LINE_STATE DTR+RTS -> " + r2);

        usbDevice = dev;
        usbConn = conn;
        epIn = in;
        epOut = out;
        usbReady = true;
        log("USB open: " + dev.getDeviceName() + " vid=0x" + Integer.toHexString(dev.getVendorId())
                + " pid=0x" + Integer.toHexString(dev.getProductId()));
        return true;
    }

    static UsbEndpoint findBulk(UsbInterface ifc, int dir) {
        for (int i = 0; i < ifc.getEndpointCount(); i++) {
            UsbEndpoint ep = ifc.getEndpoint(i);
            if (ep.getType() == UsbConstants.USB_ENDPOINT_XFER_BULK && ep.getDirection() == dir) return ep;
        }
        return null;
    }

    void closeUsb() {
        UsbDeviceConnection c = usbConn;
        usbReady = false;
        usbConn = null;
        epIn = null;
        epOut = null;
        usbDevice = null;
        if (c != null) {
            try { c.close(); } catch (Exception ignored) {}
        }
    }

    void serverLoop() throws Exception {
        ServerSocket ss = new ServerSocket(PORT, 1, InetAddress.getByName("127.0.0.1"));
        ss.setSoTimeout(1000);
        log("TCP up on 127.0.0.1:" + PORT);
        try {
            while (usbReady && running) {
                Socket c;
                try { c = ss.accept(); }
                catch (SocketTimeoutException e) { continue; }
                log("tcp client connected");
                try {
                    c.setSoTimeout(1000);
                    pump(c);
                } finally {
                    log("tcp client gone");
                    try { c.close(); } catch (Exception ignored) {}
                }
            }
        } finally {
            try { ss.close(); } catch (Exception ignored) {}
        }
    }

    void pump(Socket c) {
        final UsbDeviceConnection conn = usbConn;
        final UsbEndpoint inEp = epIn, outEp = epOut;
        if (conn == null || inEp == null || outEp == null) return;
        Thread reader = new Thread(() -> {
            byte[] buf = new byte[4096];
            try {
                OutputStream out = c.getOutputStream();
                while (usbReady && !c.isClosed()) {
                    int n = conn.bulkTransfer(inEp, buf, buf.length, 1000);
                    if (n > 0) { out.write(buf, 0, n); out.flush(); }
                }
            } catch (Exception e) {
                log("usb reader end: " + e);
            }
        }, "usb-reader");
        reader.setDaemon(true);
        reader.start();
        try {
            InputStream in = c.getInputStream();
            byte[] buf = new byte[4096];
            while (usbReady && running) {
                int n;
                try { n = in.read(buf); }
                catch (SocketTimeoutException e) { continue; }
                if (n < 0) break;
                if (n == 0) continue;
                int sent = conn.bulkTransfer(outEp, buf, n, 2000);
                if (sent < 0) { log("bulk OUT transfer failed"); break; }
            }
        } catch (Exception e) {
            log("pump end: " + e);
        } finally {
            try { c.close(); } catch (Exception ignored) {}
            reader.interrupt();
        }
    }
}
