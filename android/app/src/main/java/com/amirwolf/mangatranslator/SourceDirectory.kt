package com.amirwolf.mangatranslator

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.net.Uri
import android.text.Editable
import android.text.TextWatcher
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.JsResult
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.Toast
import com.chaquo.python.PyObject
import org.json.JSONArray
import org.json.JSONObject

object SourceDirectory {
    private const val LOCAL_ORIGIN = "https://local.mangasources/"

    private fun valid(link: String): Boolean {
        val uri = Uri.parse(link)
        val host = uri.host ?: return false
        return link.length <= 4096 && uri.scheme in listOf("https", "http") &&
            uri.userInfo == null && '.' in host && !host.startsWith("127.") &&
            !host.endsWith(".local") && link.none { it.isWhitespace() }
    }

    @SuppressLint("SetJavaScriptEnabled")
    fun show(
        activity: Activity,
        bridge: PyObject?,
        label: (String) -> String,
        open: (String) -> Unit,
        fill: (String) -> Unit,
    ) {
        if (bridge == null) {
            offline(activity, open, fill, label)
            return
        }
        val web = WebView(activity)
        val destroyed = java.util.concurrent.atomic.AtomicBoolean(false)
        val dialog = Dialog(activity, android.R.style.Theme_Black_NoTitleBar_Fullscreen)
        fun dp(v: Int): Int = android.util.TypedValue.applyDimension(
            android.util.TypedValue.COMPLEX_UNIT_DIP, v.toFloat(),
            activity.resources.displayMetrics).toInt()
        val close = android.widget.TextView(activity).apply {
            text = "✕"; setTextColor(android.graphics.Color.WHITE); textSize = 15f
            gravity = android.view.Gravity.CENTER
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL
                setColor(0x99000000.toInt())
            }
        }
        val offlineBtn = android.widget.Button(activity).apply {
            text = label("فهرست آفلاین")
            setTextColor(android.graphics.Color.WHITE)
            textSize = 13f
            stateListAnimator = null
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = dp(12).toFloat()
                setColor(0xCC17203A.toInt())
                setStroke(1, 0x33FFFFFF)
            }
            setPadding(dp(16), dp(8), dp(16), dp(8))
        }
        val toolbar = android.widget.LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = android.view.Gravity.CENTER_VERTICAL
            setBackgroundColor(0xF20A0C16.toInt())
            setPadding(dp(10), dp(6), dp(10), dp(6))
        }
        toolbar.addView(offlineBtn, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        toolbar.addView(android.widget.Space(activity), LinearLayout.LayoutParams(0, 1, 1f))
        toolbar.addView(close, LinearLayout.LayoutParams(dp(34), dp(34)))
        val root = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(0xFF0A0C16.toInt())
        }
        root.addView(toolbar, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        root.addView(web, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        dialog.setContentView(root)
        dialog.window?.apply {
            setBackgroundDrawable(android.graphics.drawable.ColorDrawable(0xFF0A0C16.toInt()))
            setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        }
        dialog.show()
        dialog.setOnKeyListener { _, keyCode, _ ->
            if (keyCode == android.view.KeyEvent.KEYCODE_BACK) {
                try { dialog.dismiss() } catch (_: Exception) {}
                true
            } else false
        }
        dialog.setOnDismissListener {
            destroyed.set(true)
            web.stopLoading()
            web.destroy()
        }
        close.setOnClickListener { dialog.dismiss() }
        offlineBtn.setOnClickListener {
            try { dialog.dismiss() } catch (_: Exception) {}
            offline(activity, open, fill, label)
        }
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
        }

        val failure = label("خطا")
        val jsBridge = object {
            @JavascriptInterface
            fun callLibrary(payloadJson: String, callbackId: String) {
                Thread {
                    val raw = try {
                        bridge.callAttr("library_call", payloadJson).toString()
                    } catch (e: Throwable) {
                        JSONObject()
                            .put("ok", false)
                            .put("error", "$failure · ${e.message.orEmpty()}")
                            .toString()
                    }
                    if (destroyed.get()) return@Thread
                    val qId = JSONObject.quote(callbackId)
                    val qRaw = JSONObject.quote(raw)
                    activity.runOnUiThread {
                        if (!destroyed.get()) {
                            try {
                                web.evaluateJavascript(
                                    "window.__mtNativeResolve && window.__mtNativeResolve($qId, $qRaw);",
                                    null,
                                )
                            } catch (_: Exception) {}
                        }
                    }
                }.start()
            }

            @JavascriptInterface
            fun openSite(url: String) {
                if (!valid(url)) return
                activity.runOnUiThread {
                    if (!destroyed.get()) {
                        dialog.dismiss()
                        open(url)
                    }
                }
            }

            @JavascriptInterface
            fun finishLinks(linksRaw: String) {
                val links = linksRaw.lines().map { it.trim() }.filter { it.isNotEmpty() }
                if (links.isEmpty() || !links.all(::valid)) return
                activity.runOnUiThread {
                    if (!destroyed.get()) {
                        dialog.dismiss()
                        fill(links.joinToString("\n"))
                    }
                }
            }

            @JavascriptInterface
            fun closeDialog() {
                activity.runOnUiThread {
                    if (!destroyed.get()) dialog.dismiss()
                }
            }

            @JavascriptInterface
            fun syncStorage(key: String, rawJson: String) {
                if (key !in listOf("mtLibraryV2", "mtHistoryV1", "mtPinnedSources", "mtAdult", "mtOnlyHealthy", "mtChapSort")) return
                try {
                    val prefs = activity.getSharedPreferences(AistudioLoginActivity.PREFS, Context.MODE_PRIVATE)
                    val cur = prefs.getString("manga_sources_ls", "") ?: ""
                    val obj = if (cur.startsWith("{")) JSONObject(cur) else JSONObject()
                    obj.put(key, rawJson)
                    prefs.edit().putString("manga_sources_ls", obj.toString()).apply()
                } catch (_: Exception) {}
            }
        }
        web.addJavascriptInterface(jsBridge, "MtAndroid")

        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val uri = request.url
                if (uri.scheme == "https" && uri.host == "local.mangasources") return false
                if (request.isForMainFrame && request.hasGesture() && valid(uri.toString())) {
                    dialog.dismiss()
                    open(uri.toString())
                }
                return true
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onJsAlert(view: WebView?, url: String?, message: String?, result: JsResult): Boolean {
                if (message == null) return false
                if (message.startsWith("MTSITE ")) {
                    result.confirm()
                    val u = message.substringAfter(' ').trim()
                    if (valid(u)) {
                        dialog.dismiss()
                        open(u)
                    }
                    return true
                }
                if (message.startsWith("MTLINKS ")) {
                    result.confirm()
                    val links = message.substringAfter(' ').lines().map { it.trim() }.filter { it.isNotEmpty() }
                    if (links.size in 1..100 && links.all(::valid)) {
                        dialog.dismiss()
                        fill(links.joinToString("\n"))
                    }
                    return true
                }
                return false
            }
        }

        val html = try {
            activity.assets.open("sources.html").bufferedReader().use { it.readText() }
        } catch (_: Exception) {
            ""
        }
        if (html.isNotEmpty()) {
            val savedLs = try {
                activity.getSharedPreferences(AistudioLoginActivity.PREFS, Context.MODE_PRIVATE)
                    .getString("manga_sources_ls", "") ?: ""
            } catch (_: Exception) { "" }
            val seededHtml = if (savedLs.startsWith("{")) {
                html.replace(
                    "window.__mtNativeBridge = true;",
                    "window.__mtNativeBridge = true;\ntry{var _sl=" + savedLs + ";for(var _k in _sl){localStorage.setItem(_k,_sl[_k])}}catch(e){}"
                )
            } else html
            val script = try {
                val ui = activity.getSharedPreferences("manga_settings", Context.MODE_PRIVATE).getString("ui_lang", "fa")
                bridge?.callAttr("interface_script", ui)?.toString().orEmpty()
            } catch (_: Exception) { "" }
            web.loadDataWithBaseURL(LOCAL_ORIGIN, seededHtml.replaceFirst("</head>", script + "</head>"), "text/html", "UTF-8", null)
        } else {
            dialog.dismiss()
            offline(activity, open, fill, label)
        }
    }

    private fun offline(activity: Activity, open: (String) -> Unit, fill: (String) -> Unit,
                        label: (String) -> String) {
        val records = activity.assets.open("sources.json").bufferedReader().use { JSONArray(it.readText()) }
        val names = mutableListOf<String>()
        val links = mutableMapOf<String, String>()
        for (i in 0 until records.length()) {
            val r = records.getJSONArray(i)
            val url = r.getString(1)
            if (!valid(url)) continue
            val text = r.getString(0) + "  ·  " + r.getString(2) + "\n" + url
            names.add(text)
            links[text] = url
        }
        val search = EditText(activity).apply {
            hint = label("جست‌وجوی نام، زبان یا دامنه")
            setSingleLine()
        }
        val results = ListView(activity)
        val rows = ArrayAdapter<String>(activity, android.R.layout.simple_list_item_1, names.toMutableList())
        results.adapter = rows
        search.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) {
                val query = s.toString().trim()
                rows.setNotifyOnChange(false)
                rows.clear()
                rows.addAll(names.filter { it.contains(query, ignoreCase = true) })
                rows.notifyDataSetChanged()
            }
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
        })
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            addView(search)
            addView(results, LinearLayout.LayoutParams(-1, 0, 1f))
        }
        val dialog = AlertDialog.Builder(activity).setTitle(label("منابع و سایت‌ها"))
            .setView(box).setNegativeButton(label("بستن"), null).show()
        dialog.window?.setLayout(-1, (activity.resources.displayMetrics.heightPixels * .86).toInt())
        results.setOnItemClickListener { _, _, index, _ ->
            val url = links[rows.getItem(index)] ?: return@setOnItemClickListener
            AlertDialog.Builder(activity).setTitle(url)
                .setItems(arrayOf(label("باز کردن در مرورگر داخلی"), label("کپی لینک"), label("قرار دادن در ورودی"))) { _, action ->
                    when (action) {
                        0 -> { dialog.dismiss(); open(url) }
                        1 -> {
                            val cb = activity.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                            cb.setPrimaryClip(ClipData.newPlainText("URL", url))
                            Toast.makeText(activity, label("لینک کپی شد"), Toast.LENGTH_SHORT).show()
                        }
                        2 -> { dialog.dismiss(); fill(url) }
                    }
                }.show()
        }
    }
}
