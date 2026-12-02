package org.plx.community
import java.util.TimeZone
fun main(){
    check(searchKey("ÉVASION") == "evasion")
    check(searchKey("L’Île") == "l’ile")
    check(searchKey("MANGA") == "manga")
    check(searchKey("007") == "007")
    TimeZone.setDefault(TimeZone.getTimeZone("Europe/Paris"))
    check(localDate("2026-11-30T22:23:39.295241+00:00") == "30/11/2026 à 23:23")
    check(localDate("2026-07-01T22:30:00Z") == "02/07/2026 à 00:30")
    check(localDate(null) == "—")
    check(localDate("invalid") == "—")
    check(262144L in 1..262144)
    val session="a".repeat(32)
    val cookie="plx_session=$session; plx_csrf=fixture"
    val hash=sessionFingerprint(cookie)
    check(hash!=null&&hash.length==64&&hash!=session)
    check(hash==sessionFingerprint("plx_csrf=changed; plx_session=$session"))
    check(sessionFingerprint("plx_session=$session; plx_session=$session")==null)
    check(sessionFingerprint("plx_session=invalid")==null)
    check(sessionFingerprint("plx_csrf=fixture")==null)
    val verified=100000L
    check(offlineLeaseAllowed(true,verified,hash,cookie,verified))
    check(offlineLeaseAllowed(true,verified,hash,cookie,verified+86400000L))
    check(!offlineLeaseAllowed(true,verified,hash,cookie,verified+86400001L))
    check(!offlineLeaseAllowed(true,verified,hash,cookie,verified-1))
    check(!offlineLeaseAllowed(true,verified,hash,"plx_session="+"b".repeat(32),verified))
    check(!offlineLeaseAllowed(true,verified,null,cookie,verified))
    check(!offlineLeaseAllowed(false,verified,hash,cookie,verified))
    println("21 contrôles JVM réussis")
}
