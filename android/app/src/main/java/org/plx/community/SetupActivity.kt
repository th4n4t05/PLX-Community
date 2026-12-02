package org.plx.community

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.view.WindowManager
import android.widget.*

/** An origin is selected once. Changing instance requires Android Clear storage.
 * This avoids cookie sharing and races with jobs and local caches. */
internal object Instance {
    @Volatile private var configured: String? = null
    val origin: String get() = checkNotNull(configured) { "Configure PLX first" }
    fun ready() = configured != null
    @Synchronized fun load(c: Context) {
        val raw = c.getSharedPreferences("instance", Context.MODE_PRIVATE).getString("origin", null) ?: return
        val canonical = runCatching { canonicalOrigin(raw) }.getOrNull() ?: return
        if (configured == null) configured = canonical
    }
    @Synchronized fun select(c: Context, raw: String) {
        check(configured == null)
        val normalized = canonicalOrigin(raw)
        check(c.getSharedPreferences("instance", Context.MODE_PRIVATE).edit().putString("origin", normalized).commit())
        configured = normalized
    }
}
class PlxApplication : Application() {
    override fun onCreate() { super.onCreate(); Instance.load(this); Net.uiLanguage=getString(R.string.native_language_code) }
}
class SetupActivity : Activity() {
    private fun openMain() { startActivity(Intent(this, MainActivity::class.java)); finish() }
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        if (Instance.ready()) { openMain(); return }
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(32,32,32,32); setBackgroundColor(Color.rgb(16,22,32)) }
        val scroll = ScrollView(this).apply { addView(root); isFillViewport = true }
        fun label(s: String, size: Float) = TextView(this).apply { text=s; textSize=size; setTextColor(Color.rgb(231,239,244)); setPadding(0,16,0,16) }
        root.addView(label("PLX · Community Edition",26f))
        root.addView(label(getString(R.string.setup_intro),16f))
        val input = EditText(this).apply { hint="https://plx.example.org"; inputType=android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI; setSingleLine(true) }
        root.addView(input)
        root.addView(Button(this).apply { text=getString(R.string.setup_save); setOnClickListener {
            try {
                val origin = canonicalOrigin(input.text.toString())
                android.app.AlertDialog.Builder(this@SetupActivity).setTitle(getString(R.string.setup_confirm_title)).setMessage(origin+"\n\n"+getString(R.string.setup_confirm_body)).setNegativeButton(getString(R.string.setup_cancel),null).setPositiveButton(getString(R.string.setup_confirm)) { _,_ ->
                    try { Instance.select(this@SetupActivity,origin); openMain() } catch (_:Exception) { input.error=getString(R.string.setup_error) }
                }.show()
            } catch (_:Exception) { input.error=getString(R.string.setup_invalid_origin) }
        } })
        root.addView(label(getString(R.string.creator_credit),12f).apply { gravity=Gravity.END })
        setContentView(scroll)
    }
}
