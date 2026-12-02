package org.plx.community
import java.text.Normalizer
import java.util.Locale
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
internal fun searchKey(value:String):String=Normalizer.normalize(value,Normalizer.Form.NFD).replace(Regex("\\p{M}+"),"").lowercase(Locale.ROOT)
internal fun localDate(value:String?, locale:Locale=Locale.FRANCE):String=try{Instant.parse(value).atZone(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern(if(locale.language=="en") "dd/MM/yyyy HH:mm" else "dd/MM/yyyy 'à' HH:mm",locale))}catch(_:Exception){"—"}

// Only the server session cookie identifies the offline lease. CSRF and
// presentation cookies may change independently. Never store the raw cookie.
internal fun sessionFingerprint(cookie:String):String? {
    val sessions=cookie.split(';').map{it.trim()}.filter{it.substringBefore('=')=="plx_session"}
    val value=sessions.singleOrNull()?.substringAfter('=',"")?:return null
    if(!value.matches(Regex("[a-z0-9]{32}")))return null
    return java.security.MessageDigest.getInstance("SHA-256").digest(value.toByteArray(Charsets.UTF_8))
        .joinToString(""){"%02x".format(it.toInt() and 255)}
}
internal fun offlineLeaseAllowed(enabled:Boolean,verified:Long?,stored:String?,cookie:String,now:Long):Boolean {
    if(!enabled||verified==null||verified<=0||now<verified||stored.isNullOrEmpty())return false
    return now-verified<=86400000L&&stored==sessionFingerprint(cookie)
}
