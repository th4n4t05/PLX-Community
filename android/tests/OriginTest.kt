package org.plx.community
fun main(){
    val ok=mapOf("https://PLX.example.org/" to "https://plx.example.org", "https://plx.example.org:443" to "https://plx.example.org", "https://plx.example.org:8443" to "https://plx.example.org:8443", " https://sub.example.org " to "https://sub.example.org")
    for((raw,expected) in ok) check(canonicalOrigin(raw)==expected)
    val bad=listOf("", "http://plx.example.org", "https://user@plx.example.org", "https://plx.example.org/path", "https://plx.example.org?x=1", "https://plx.example.org#x", "https://plx.example.org:0", "https://plx.example.org:99999", "https://plx.example.org:", "https://plx.example.org:0443", "https://127.0.0.1", "https://localhost", "https://plx.example.org.", "https://plx.example.org\\evil", "https://plx.example.org%2fother", "https://plx.example.org\n.evil.org", "https://-plx.example.org", "https://plx.example.org@evil.example.org")
    for(raw in bad) check(runCatching{canonicalOrigin(raw)}.isFailure){"accepted: $raw"}
    val origin = "https://plx.example.org"
    check(trustedUrl("https://plx.example.org:443/login/",origin))
    check(trustedUrl("https://PLX.example.org/catalogue/?q=test",origin))
    val blocked = listOf("https://evil.example.org/login/", "http://plx.example.org/login/", "https://plx.example.org:8443/login/", "https://plx.example.org@evil.example.org/login/", "https://plx.example.org.evil.example.org/", "https://plx.example.org\\@evil.example.org/")
    for (url in blocked) check(!trustedUrl(url, origin))
    println("${ok.size+bad.size+blocked.size+2} origin/navigation tests passed")
}
