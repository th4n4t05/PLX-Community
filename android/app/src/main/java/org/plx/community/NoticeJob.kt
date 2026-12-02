package org.plx.community

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Intent
import android.os.Build
import android.content.pm.PackageManager
import android.Manifest

/** Best-effort background polling, not remote push. No passwords or tokens persisted by this service. */
class NoticeJob:JobService(){
    @Volatile private var cancelled=false
    override fun onStartJob(params:JobParameters):Boolean{
        cancelled=false
        if(!Instance.ready())return false
        val cookie=Net.cookie()
        if(cookie.isBlank())return false
        Thread{
            try{
                val j=Net.json(API+"session/",cookie);if(cancelled||Net.cookie()!=cookie)return@Thread
                val prefs=getSharedPreferences("notices",MODE_PRIVATE);val user=j.getLong("user_id")
                val same=prefs.getLong("user",-1)==user
                val notice=j.getLong("notice_latest");val new=j.getLong("new_latest");val pending=j.getLong("pending_latest")
                val changed=same&&(notice>prefs.getLong("notice",0)||new>prefs.getLong("new",0)||pending>prefs.getLong("pending",0))
                if(changed&&(Build.VERSION.SDK_INT<33||checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED)){
                    val manager=getSystemService(NOTIFICATION_SERVICE) as NotificationManager
                    manager.createNotificationChannel(NotificationChannel("plx",getString(R.string.native_alert_channel),NotificationManager.IMPORTANCE_DEFAULT))
                    val open=PendingIntent.getActivity(this,0,Intent(this,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
                    manager.notify(71,Notification.Builder(this,"plx").setSmallIcon(R.drawable.plx_icon).setContentTitle("PLX").setContentText(getString(R.string.native_alert_body)).setVisibility(Notification.VISIBILITY_PRIVATE).setContentIntent(open).setAutoCancel(true).build())
                }
                prefs.edit().putLong("user",user).putLong("notice",notice).putLong("new",new).putLong("pending",pending).apply()
            }catch(_:Exception){}finally{if(!cancelled)jobFinished(params,false)}
        }.start();return true
    }
    override fun onStopJob(params:JobParameters):Boolean{cancelled=true;return true}
}
