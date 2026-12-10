package com.robertanrob.handyassistent.android

import android.content.Context
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.input.InputManager
import android.os.Build
import android.view.Display
import android.view.WindowManager
import com.robertanrob.handyassistent.logik.Rahmenbild

internal class Rahmenfenster(context: Context) {
    private val fensterContext = if (Build.VERSION.SDK_INT >= 30) {
        val display = context.getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
        context.createDisplayContext(display)
            .createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null)
    } else context
    private val fenster = fensterContext.getSystemService(WindowManager::class.java)
    private var rand: StatusAnzeigeView? = null

    fun anzeigen(bild: Rahmenbild?): Boolean {
        if (bild == null) {
            rand?.let { fenster.removeViewImmediate(it) }
            rand = null
            return false
        }
        rand?.let {
            it.zeigen(bild)
            return true
        }
        val view = StatusAnzeigeView(fensterContext).also { it.zeigen(bild) }
        val parameter = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT
        ).apply {
            if (Build.VERSION.SDK_INT >= 30) {
                setFitInsetsTypes(0)
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
            } else if (Build.VERSION.SDK_INT >= 28) {
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
            // Android 12 prüft die Fenster-Deckkraft auch in der transparenten Mitte.
            if (Build.VERSION.SDK_INT >= 31) {
                alpha = fensterContext.getSystemService(InputManager::class.java).maximumObscuringOpacityForTouch
            }
            windowAnimations = 0
            title = "Assistenz-Statusanzeige"
        }
        return try {
            fenster.addView(view, parameter)
            rand = view
            true
        } catch (e: RuntimeException) {
            Protokollierer.fehler("statusrahmen", e)
            false
        }
    }
}
