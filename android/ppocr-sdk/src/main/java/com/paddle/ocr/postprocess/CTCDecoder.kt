
package com.paddle.ocr.postprocess

object CTCDecoder {
    private const val BLANK_IDX = 0

    fun decode(output: FloatArray, shape: LongArray, characterList: List<String>): List<Pair<String, Float>> {
        val batchSize = shape[0].toInt()
        val timeSteps = shape[1].toInt()
        val numClasses = shape[2].toInt()

        val results = mutableListOf<Pair<String, Float>>()
        for (b in 0 until batchSize) {
            val baseOffset = b * timeSteps * numClasses

            val sb = StringBuilder()
            var prevIdx = -1
            var sum = 0.0
            var count = 0
            for (t in 0 until timeSteps) {
                val offset = baseOffset + t * numClasses
                var maxIdx = 0
                var maxVal = output[offset]
                for (c in 1 until numClasses) {
                    val v = output[offset + c]
                    if (v > maxVal) {
                        maxVal = v
                        maxIdx = c
                    }
                }
                if (maxIdx != BLANK_IDX && maxIdx != prevIdx && maxIdx <= characterList.size) {
                    sb.append(characterList[maxIdx - 1])
                    sum += maxVal
                    count++
                }
                prevIdx = maxIdx
            }
            val confidence = if (count > 0) (sum / count).toFloat() else 0f
            results.add(Pair(sb.toString(), confidence))
        }
        return results
    }
}
