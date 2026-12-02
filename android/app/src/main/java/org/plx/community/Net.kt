package org.plx.community

import android.webkit.CookieManager
import java.net.URL
import java.net.URLEncoder
import javax.net.ssl.HttpsURLConnection
import java.io.IOException
import org.json.JSONObject
import java.io.OutputStream
import java.io.ByteArrayOutputStream

internal val HOST: String get() = Instance.origin
internal val API: String get() = "$HOST/api/v1/mobile/"
internal val API2: String get() = "$HOST/api/v2/mobile/"
internal class HttpFailure(val status: Int) : IOException("HTTP $status")
internal object Net {
    @Volatile var uiLanguage: String = "fr"
    fun cookie(): String = CookieManager.getInstance().getCookie(HOST).orEmpty()
    private fun connection(path: String, cookie:String): HttpsURLConnection {
        require(path.startsWith(API)||path.startsWith(API2)||path.matches(Regex(Regex.escape(HOST)+"/(catalogue/[0-9]+/affiche|avatars/(bibliotheque|personnel)/[0-9]+)/")))
        return (URL(path).openConnection() as HttpsURLConnection).apply {
            instanceFollowRedirects=false; connectTimeout=15000;readTimeout=25000
            if(cookie.isNotBlank())setRequestProperty("Cookie",cookie)
            setRequestProperty("Accept","application/json, application/vnd.android.package-archive, image/jpeg")
            if(path.startsWith(API2))setRequestProperty("X-PLX-Language",uiLanguage)
            useCaches=false
        }
    }
    fun json(path:String, cookie:String): JSONObject = request(path,cookie,null,"")
    fun post(path:String,cookie:String,csrf:String,fields:Map<String,String>):JSONObject {
        require(path.startsWith(API2));return request(path,cookie,fields,csrf)
    }
    private fun request(path:String,cookie:String,fields:Map<String,String>?,csrf:String):JSONObject {
        val c=connection(path,cookie)
        try {
            if(fields!=null){c.requestMethod="POST";c.doOutput=true;c.setRequestProperty("Content-Type","application/x-www-form-urlencoded; charset=UTF-8");c.setRequestProperty("X-CSRFToken",csrf);c.setRequestProperty("Origin",HOST);val data=fields.entries.joinToString("&"){URLEncoder.encode(it.key,"UTF-8")+"="+URLEncoder.encode(it.value,"UTF-8")}.toByteArray(Charsets.UTF_8);c.setFixedLengthStreamingMode(data.size);c.outputStream.use{it.write(data)}}
            if(c.responseCode!=200)throw HttpFailure(c.responseCode)
            if(!c.contentType.orEmpty().startsWith("application/json"))throw IOException("Réponse invalide")
            val out=ByteArrayOutputStream();copy(c,out,2L*1024*1024)
            if(path==API2+"profile/"&&cookie==Net.cookie()){
                c.headerFields.entries.filter{it.key?.equals("Set-Cookie",true)==true}.flatMap{it.value.orEmpty()}.filter{it.startsWith("plx_csrf=")}.forEach{CookieManager.getInstance().setCookie(HOST,it)}
                CookieManager.getInstance().flush()
            }
            return JSONObject(out.toString("UTF-8"))
        } finally {c.disconnect()}
    }
    fun uploadAvatar(data:ByteArray,cookie:String,csrf:String):JSONObject {
        require(data.size in 1..(2*1024*1024));val boundary="PLX"+java.util.UUID.randomUUID().toString().replace("-","")
        val head=("--$boundary\r\nContent-Disposition: form-data; name=\"action\"\r\n\r\npersonal\r\n--$boundary\r\nContent-Disposition: form-data; name=\"image\"; filename=\"avatar.img\"\r\nContent-Type: application/octet-stream\r\n\r\n").toByteArray(Charsets.UTF_8)
        val end="\r\n--$boundary--\r\n".toByteArray(Charsets.UTF_8);val c=connection(API2+"avatars/choose/",cookie)
        try{c.requestMethod="POST";c.doOutput=true;c.setRequestProperty("Content-Type","multipart/form-data; boundary=$boundary");c.setRequestProperty("Origin",HOST);c.setRequestProperty("X-CSRFToken",csrf);c.setFixedLengthStreamingMode(head.size+data.size+end.size);c.outputStream.use{it.write(head);it.write(data);it.write(end)};if(c.responseCode!=200)throw HttpFailure(c.responseCode);val out=ByteArrayOutputStream();copy(c,out,2L*1024*1024);return JSONObject(out.toString("UTF-8"))}finally{c.disconnect()}
    }
    fun image(path:String,cookie:String):ByteArray? {
        require(path.startsWith("/catalogue/")||path.startsWith("/avatars/"));val c=connection(HOST+path,cookie)
        try{if(c.responseCode!=200||!c.contentType.orEmpty().startsWith("image/jpeg"))return null
            val out=ByteArrayOutputStream();copy(c,out,256L*1024);return out.toByteArray()
        }finally{c.disconnect()}
    }
    fun apk(path:String,cookie:String,out:OutputStream,limit:Long):Long {
        val c=connection(path,cookie)
        try {if(c.responseCode!=200)throw HttpFailure(c.responseCode);if(!c.contentType.orEmpty().startsWith("application/vnd.android.package-archive"))throw IOException("Format invalide");return copy(c,out,limit)}finally{c.disconnect()}
    }
    private fun copy(c:HttpsURLConnection,out:OutputStream,limit:Long):Long {
        var total=0L;c.inputStream.use{input->val buf=ByteArray(8192);while(true){val n=input.read(buf);if(n<0)break;total+=n;if(total>limit)throw IOException("Réponse trop grande");out.write(buf,0,n)}};return total
    }
}
