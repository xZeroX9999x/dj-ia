package com.djia.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/** Servicio en primer plano de reproducción: evita que Android congele la app con la pantalla bloqueada o en segundo plano. */
public class PlayService extends Service {
    PowerManager.WakeLock cpu;
    WifiManager.WifiLock wifi;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String act = intent != null ? intent.getAction() : null;
        if ("pause".equals(act) || "next".equals(act)) MainActivity.press(act); // mismos botones que en pantalla
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            getSystemService(NotificationManager.class).createNotificationChannel(
                    new NotificationChannel("dj", "DJ IA", NotificationManager.IMPORTANCE_LOW));
            b = new Notification.Builder(this, "dj");
        } else {
            b = new Notification.Builder(this);
        }
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification n = b.setSmallIcon(android.R.drawable.ic_media_play)
                .setContentTitle("DJ IA")
                .setContentText("Sonando en segundo plano")
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(action("pause", android.R.drawable.ic_media_pause, "Pausa / Reanudar", 1))
                .addAction(action("next", android.R.drawable.ic_media_next, "Siguiente", 2))
                .build();
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        else startForeground(1, n);
        if (cpu == null) {
            cpu = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "djia:play");
            cpu.acquire();
            wifi = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE))
                    .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "djia:stream");
            wifi.acquire();
        }
        return START_NOT_STICKY;
    }

    Notification.Action action(String act, int icon, String title, int code) {
        PendingIntent pi = PendingIntent.getService(this, code, new Intent(this, PlayService.class).setAction(act),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Action.Builder(Icon.createWithResource(this, icon), title, pi).build();
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        // al quitar la app de recientes, se apaga todo (música, servidor y servicio)
        stopSelf();
        android.os.Process.killProcess(android.os.Process.myPid());
    }

    @Override
    public void onDestroy() {
        if (cpu != null && cpu.isHeld()) cpu.release();
        if (wifi != null && wifi.isHeld()) wifi.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
