package org.plx.community

import java.net.URI
import java.util.Locale

/** No userinfo, path, query, fragment, cleartext or ambiguous hostname. */
internal fun canonicalOrigin(input: String): String {
    val raw = input.trim()
    require(raw.length in 1..300 && raw.all { it.code in 33..126 })
    val u = URI(raw)
    require(u.scheme.equals("https", true) && u.rawUserInfo == null && u.rawQuery == null && u.rawFragment == null)
    require(u.rawPath.isNullOrEmpty() || u.rawPath == "/")
    val host = requireNotNull(u.host).lowercase(Locale.ROOT)
    val labels = host.split('.')
    require(host.length <= 253 && labels.size >= 2 && labels.all { it.matches(Regex("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")) } && labels.last().any { it in 'a'..'z' })
    require(u.port == -1 || u.port in 1..65535)
    require(u.rawAuthority.equals(host + if (u.port == -1) "" else ":${u.port}", ignoreCase = true))
    return "https://$host" + if (u.port == -1 || u.port == 443) "" else ":${u.port}"
}

/** WebView navigation must have the exact configured HTTPS origin. */
internal fun trustedUrl(url: String, origin: String): Boolean = runCatching {
    val u = URI(url)
    u.scheme.equals("https", true) && u.rawUserInfo == null &&
        canonicalOrigin("https://${u.rawAuthority}") == origin
}.getOrDefault(false)
