plugins { id("org.jetbrains.kotlin.jvm") }

kotlin {
    jvmToolchain(17)
    sourceSets.named("main") {
        kotlin.srcDirs("../app/src/main/java", "../tests")
        kotlin.include(
            "org/plx/community/Origin.kt",
            "org/plx/community/CatalogLogic.kt",
            "OriginTest.kt",
            "CatalogLogicTest.kt"
        )
    }
}

val originChecks by tasks.registering(JavaExec::class) {
    group = "verification"
    dependsOn(tasks.named("classes"))
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("org.plx.community.OriginTestKt")
}
val catalogChecks by tasks.registering(JavaExec::class) {
    group = "verification"
    dependsOn(tasks.named("classes"))
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("org.plx.community.CatalogLogicTestKt")
}
tasks.named("check") { dependsOn(originChecks, catalogChecks) }
