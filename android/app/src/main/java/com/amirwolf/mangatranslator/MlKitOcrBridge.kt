package com.amirwolf.mangatranslator

import android.graphics.BitmapFactory
import android.os.Looper
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.TextRecognizer
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions
import com.google.mlkit.vision.text.japanese.JapaneseTextRecognizerOptions
import com.google.mlkit.vision.text.korean.KoreanTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import org.json.JSONArray
import java.util.concurrent.TimeUnit

/** Bundled models. Only one script is resident, across all pages in a chapter. */
object MlKitOcrBridge {
    private var script = ""
    private var client: TextRecognizer? = null

    private fun recognizer(lang: String): TextRecognizer {
        client?.let { if (script == lang) return it else it.close() }
        client = null
        val next = when (lang) {
            "ja" -> TextRecognition.getClient(JapaneseTextRecognizerOptions.Builder().build())
            "ko" -> TextRecognition.getClient(KoreanTextRecognizerOptions.Builder().build())
            "zh" -> TextRecognition.getClient(ChineseTextRecognizerOptions.Builder().build())
            "latin" -> TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
            else -> error("Unsupported script")
        }
        script = lang
        client = next
        return next
    }

    @JvmStatic
    @Synchronized
    fun recognize(png: ByteArray, lang: String): String {
        check(Looper.myLooper() != Looper.getMainLooper())
        val bitmap = requireNotNull(BitmapFactory.decodeByteArray(png, 0, png.size))
        val task = recognizer(lang).process(InputImage.fromBitmap(bitmap, 0))
        try {
            val result = Tasks.await(task, 12, TimeUnit.SECONDS)
            val rows = JSONArray()
            for (block in result.textBlocks) for (line in block.lines) {
                val points = line.cornerPoints ?: continue
                if (points.size != 4) continue
                val row = JSONArray().put(line.text).put(line.confidence.toDouble())
                for (p in points) row.put(p.x).put(p.y)
                rows.put(row)
            }
            return rows.toString()
        } finally {
            // A timed-out task can still be reading its bitmap.
            if (task.isComplete) bitmap.recycle()
        }
    }
}
