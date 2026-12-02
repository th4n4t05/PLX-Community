package org.plx.community
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Handler
import android.os.Looper
import android.widget.ImageView
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong

/** Private thumbnail cache. Files are keyed by version, not title. Only visible cells request images. */
internal class PosterStore(context:Context){
    private val dir=File(context.cacheDir,"posters-v2")
    private val workers=Executors.newFixedThreadPool(3)
    private val ui=Handler(Looper.getMainLooper())
    private val serial=AtomicLong(0)
    private val lock=Any()
    @Volatile private var owner=""
    @Volatile private var limit=50L*1024*1024
    fun limit(mib:Int){limit=mib.toLong()*1024*1024;workers.execute{synchronized(lock){trim()}}}
    fun setOwner(id:String){synchronized(lock){if(owner!=id){serial.incrementAndGet();owner=id;val marker=File(dir,"owner");if(marker.takeIf{it.isFile}?.readText()!=id){dir.deleteRecursively();dir.mkdirs();marker.writeText(id)}}}}
    fun clear(){synchronized(lock){serial.incrementAndGet();owner="";dir.deleteRecursively()}}
    private fun trim(){val files=dir.listFiles()?.filter{it.isFile&&it.name.endsWith(".jpg")}?.sortedBy{it.lastModified()}.orEmpty();var bytes=files.sumOf{it.length()};for(f in files){if(bytes<=limit)break;val n=f.length();if(f.delete())bytes-=n}}
    private fun decode(bytes:ByteArray):Bitmap?{val b=BitmapFactory.Options().apply{inJustDecodeBounds=true};BitmapFactory.decodeByteArray(bytes,0,bytes.size,b);if(b.outWidth !in 1..512||b.outHeight !in 1..512)return null;return BitmapFactory.decodeByteArray(bytes,0,bytes.size)}
    fun load(view:ImageView,path:String,key:String?,online:Boolean,cookie:String,save:Boolean){
        val ticket=Any();view.tag=ticket;view.setImageDrawable(null)
        val epoch=serial.get();if(owner.isBlank())return
        val safe=key?.takeIf{it.matches(Regex("[0-9]+-[a-f0-9]{24}\\.jpg"))}
        workers.execute{
            try{
                if(serial.get()!=epoch)return@execute
                var bytes:ByteArray?=null
                if(save&&safe!=null)synchronized(lock){if(serial.get()==epoch){val f=File(dir,safe);if(f.isFile&&f.length() in 1..262144){bytes=f.readBytes();f.setLastModified(System.currentTimeMillis())}}}
                if(bytes==null&&online&&cookie.isNotBlank()){
                    bytes=Net.image(path,cookie)
                    val downloaded=bytes
                    if(downloaded!=null&&save&&safe!=null)synchronized(lock){if(serial.get()==epoch&&Net.cookie()==cookie){dir.mkdirs();File(dir,safe).writeBytes(downloaded);trim()}}
                }
                val bitmap=bytes?.let{decode(it)}
                if(bitmap!=null)ui.post{if(serial.get()==epoch&&view.tag===ticket)view.setImageBitmap(bitmap)}
            }catch(_:Exception){}
        }
    }
    fun close(){serial.incrementAndGet();workers.shutdownNow()}
}
