package org.voxquieta.app.presentation.components

import androidx.compose.ui.geometry.Rect
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Pure JVM tests for [computeBubblePlacement] (BITB-385). Density 1: dp == px. */
class SpotlightPlacementTest {

    private val w = 400f
    private val h = 800f
    private val pad = 8f
    private val margin = 16f
    private val gap = 12f
    private val maxW = 360f
    private val arrowHalf = 8f
    private val edgeInset = 12f
    private val topInset = 24f
    private val bottomInset = 48f
    private val bubbleH = 160f

    private fun place(
        target: Rect,
        cw: Float = w,
        ch: Float = h,
        bh: Float = bubbleH,
        max: Float = maxW,
        top: Float = topInset,
        bottom: Float = bottomInset,
    ) = computeBubblePlacement(
        target, cw, ch, bh, pad, margin, gap, max, arrowHalf, edgeInset, top, bottom,
    )

    private val menu = Rect(4f, 40f, 52f, 88f)
    private val menuRtl = Rect(w - 52f, 40f, w - 4f, 88f)
    private val chip = Rect(150f, 40f, 250f, 88f)
    private val lang = Rect(320f, 40f, 368f, 88f)
    private val input = Rect(16f, 700f, 384f, 760f)

    private fun hole(r: Rect) = Rect(r.left - pad, r.top - pad, r.right + pad, r.bottom + pad)

    private fun BubblePlacement.rect(bh: Float = bubbleH) = Rect(left, top, left + width, top + bh)

    @Test
    fun `top-left target puts bubble below at left margin with arrow under icon`() {
        val p = place(menu)
        assertTrue(p.below)
        assertEquals(margin, p.left, 0.01f)
        // Icon centre is 12px from the bubble's left edge: the arrow stops short of the edge.
        assertEquals(edgeInset + arrowHalf, p.arrowX, 0.01f)
    }

    @Test
    fun `top-right target clamps bubble to right margin`() {
        val p = place(lang)
        assertTrue(p.below)
        assertEquals(w - margin, p.left + p.width, 0.01f)
        assertEquals(lang.center.x - p.left, p.arrowX, 0.01f)
    }

    @Test
    fun `bottom target puts bubble above the hole`() {
        val p = place(input)
        assertFalse(p.below)
        assertTrue(p.top + bubbleH <= input.top - pad - gap + 0.01f)
    }

    @Test
    fun `bubble never intersects the padded hole for all phone targets`() {
        for (t in listOf(menu, chip, lang, input)) {
            val p = place(t)
            val r = p.rect()
            val hl = hole(t)
            val overlaps = r.left < hl.right && r.right > hl.left && r.top < hl.bottom && r.bottom > hl.top
            assertFalse("overlap for $t", overlaps)
            assertTrue(r.left >= margin - 0.01f && r.right <= w - margin + 0.01f)
        }
    }

    @Test
    fun `tablet width caps bubble and centres on target when possible`() {
        val target = Rect(780f, 40f, 828f, 88f)
        val p = place(target, cw = 1600f, max = 360f)
        assertEquals(360f, p.width, 0.01f)
        assertEquals(target.center.x, p.left + p.width / 2f, 0.01f)
        assertEquals(p.width / 2f, p.arrowX, 0.01f)
    }

    @Test
    fun `rtl mirrored menu icon clamps right and arrow sits under it`() {
        val p = place(menuRtl)
        assertTrue(p.below)
        assertEquals(w - margin, p.left + p.width, 0.01f)
        // Icon centre (372) is past the clamp limit: the arrow stops at the right edge inset.
        assertEquals(p.width - edgeInset - arrowHalf, p.arrowX, 0.01f)
    }

    @Test
    fun `arrow is clamped away from corners for a target at the far edge`() {
        val edge = Rect(0f, 40f, 10f, 60f)
        val p = place(edge)
        assertEquals(edgeInset + arrowHalf, p.arrowX, 0.01f)
        val edgeR = Rect(w - 10f, 40f, w, 60f)
        val q = place(edgeR)
        assertEquals(q.width - edgeInset - arrowHalf, q.arrowX, 0.01f)
    }

    @Test
    fun `top inset pushes a below bubble down when target is near the top`() {
        val t = Rect(100f, -60f, 148f, -20f)
        val p = place(t, top = 100f)
        assertTrue(p.below)
        assertEquals(100f + margin, p.top, 0.01f)
    }

    @Test
    fun `above bubble respects top inset`() {
        val p = place(Rect(100f, 790f, 148f, 800f), bh = 900f)
        assertTrue(p.top >= topInset + margin)
    }

    @Test
    fun `zero bubble height does not crash`() {
        val p = place(input, bh = 0f)
        assertFalse(p.below)
        assertEquals(input.top - pad - gap, p.top, 0.01f)
    }

    @Test
    fun `container narrower than two margins does not throw`() {
        val p = place(menu, cw = 20f, max = 360f)
        assertEquals(0f, p.width, 0.01f)
        assertEquals(margin, p.left, 0.01f)
        assertEquals(0f, p.arrowX, 0.01f)
    }

    @Test
    fun `below bubble is lifted to stay above the bottom inset in a short container`() {
        // Landscape-like height: raw top 108 would end at 268 > 300 - 48 - 16.
        val p = place(menu, ch = 300f)
        assertTrue(p.below)
        assertEquals(300f - bottomInset - margin - bubbleH, p.top, 0.01f)
    }

    @Test
    fun `top bound wins when the container is too short for the bubble`() {
        val p = place(menu, ch = 200f)
        assertEquals(topInset + margin, p.top, 0.01f)
    }
}
