package org.voxquieta.app.presentation.components

import android.content.Context
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.activity.compose.LocalOnBackPressedDispatcherOwner
import androidx.activity.OnBackPressedDispatcher
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Button
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.click
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.dp
import org.robolectric.annotation.Config
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.voxquieta.app.R
import org.voxquieta.app.testing.ComposeTestHarness

/**
 * Robolectric-backed Compose UI tests for [FeatureSpotlight] (BITB-142, BITB-385).
 *
 * Verifies the overlay shows when tour_seen=false, hides after completion,
 * and basic RTL layout works.
 *
 * Test-body strings are resolved OUTSIDE composition via [appContext] (the
 * repo idiom, cf. AboutIntroBottomSheetComposeTest): a private @Composable
 * stringResource() helper cannot be invoked from a non-composable test body.
 * `assertDoesNotExist()` is a member of SemanticsNodeInteraction (like
 * `assertExists()`), so it is used WITHOUT an import.
 */
class FeatureSpotlightComposeTest : ComposeTestHarness() {

    private val appContext: Context = ApplicationProvider.getApplicationContext()

    private fun target(bounds: Rect, n: Int): SpotlightTarget {
        val (title, caption) = when (n) {
            1 -> R.string.tour_step_1_title to R.string.tour_step_1_drawer
            2 -> R.string.tour_step_2_title to R.string.tour_step_2_translation
            3 -> R.string.tour_step_3_title to R.string.tour_step_3_language
            else -> R.string.tour_step_4_title to R.string.tour_step_4_input
        }
        return SpotlightTarget(bounds = bounds, titleRes = title, captionRes = caption)
    }

    private val fourTargets = listOf(
        target(Rect(100f, 100f, 200f, 200f), 1),
        target(Rect(300f, 100f, 400f, 200f), 2),
        target(Rect(100f, 300f, 200f, 400f), 3),
        target(Rect(300f, 300f, 400f, 400f), 4),
    )

    private fun str(id: Int) = appContext.getString(id)

    @Test
    fun `spotlight shows when tour not seen and hides after Done`() {
        var completed = false

        setContentThemed {
            var showTour by remember { mutableStateOf(true) }
            Box(modifier = Modifier.fillMaxSize()) {
                Text(text = "Main content", modifier = Modifier.fillMaxSize().wrapContentSize(Alignment.Center))
                if (showTour) {
                    FeatureSpotlight(
                        targets = fourTargets,
                        onComplete = {
                            showTour = false
                            completed = true
                        },
                    )
                }
            }
        }

        composeRule.onNodeWithText(str(R.string.tour_step_1_drawer)).assertIsDisplayed()
        composeRule.onNodeWithText(appContext.getString(R.string.tour_step_indicator, 1, 4)).assertIsDisplayed()

        composeRule.onNodeWithText(str(R.string.tour_next)).performClick()
        composeRule.waitForIdle()
        composeRule.onNodeWithText(str(R.string.tour_step_2_translation)).assertIsDisplayed()
        composeRule.onNodeWithText(appContext.getString(R.string.tour_step_indicator, 2, 4)).assertIsDisplayed()

        composeRule.onNodeWithText(str(R.string.tour_next)).performClick()
        composeRule.waitForIdle()
        composeRule.onNodeWithText(str(R.string.tour_step_3_language)).assertIsDisplayed()

        composeRule.onNodeWithText(str(R.string.tour_next)).performClick()
        composeRule.waitForIdle()
        composeRule.onNodeWithText(str(R.string.tour_step_4_input)).assertIsDisplayed()
        composeRule.onNodeWithText(appContext.getString(R.string.tour_step_indicator, 4, 4)).assertIsDisplayed()

        composeRule.onNodeWithText(str(R.string.tour_done)).performClick()
        composeRule.waitForIdle()

        assertTrue(completed)
        composeRule.onNodeWithTag("spotlight_overlay").assertDoesNotExist()
    }

    @Test
    fun `spotlight can be skipped at any step`() {
        var completed = false

        setContentThemed {
            var showTour by remember { mutableStateOf(true) }
            Box(modifier = Modifier.fillMaxSize()) {
                Text(text = "Main content", modifier = Modifier.fillMaxSize().wrapContentSize(Alignment.Center))
                if (showTour) {
                    FeatureSpotlight(
                        targets = fourTargets.take(2),
                        onComplete = {
                            showTour = false
                            completed = true
                        },
                    )
                }
            }
        }

        composeRule.onNodeWithTag("spotlight_overlay").assertIsDisplayed()
        composeRule.onNodeWithText(str(R.string.tour_skip)).performClick()
        composeRule.waitForIdle()

        assertTrue(completed)
        composeRule.onNodeWithTag("spotlight_overlay").assertDoesNotExist()
    }

    @Test
    fun `bubble shows localized title and caption for first and last step`() {
        setContentThemed { FeatureSpotlight(targets = fourTargets, onComplete = {}) }

        composeRule.onNodeWithTag("spotlight_title").assertIsDisplayed()
        composeRule.onNodeWithText(str(R.string.tour_step_1_title)).assertIsDisplayed()
        composeRule.onNodeWithText(str(R.string.tour_step_1_drawer)).assertIsDisplayed()

        repeat(3) {
            composeRule.onNodeWithText(str(R.string.tour_next)).performClick()
            composeRule.waitForIdle()
        }
        composeRule.onNodeWithText(str(R.string.tour_step_4_title)).assertIsDisplayed()
        composeRule.onNodeWithText(str(R.string.tour_step_4_input)).assertIsDisplayed()
    }

    @Test
    fun `Next and Skip live inside the bubble`() {
        setContentThemed { FeatureSpotlight(targets = fourTargets, onComplete = {}) }

        val inBubble = hasAnyAncestor(hasTestTag("spotlight_bubble"))
        composeRule.onNode(hasText(str(R.string.tour_next)) and inBubble).assertIsDisplayed()
        composeRule.onNode(hasText(str(R.string.tour_skip)) and inBubble).assertIsDisplayed()
    }

    @Test
    fun `system back completes the tour`() {
        var completed = false
        var dispatcher: OnBackPressedDispatcher? = null

        setContentThemed {
            dispatcher = LocalOnBackPressedDispatcherOwner.current?.onBackPressedDispatcher
            FeatureSpotlight(targets = fourTargets, onComplete = { completed = true })
        }
        composeRule.waitForIdle()

        composeRule.runOnUiThread { dispatcher!!.onBackPressed() }
        composeRule.waitForIdle()

        assertTrue(completed)
    }

    @Test
    fun `scrim swallows taps so content underneath is not clicked`() {
        var clicks = 0

        setContentThemed {
            Box(modifier = Modifier.fillMaxSize()) {
                Button(onClick = { clicks++ }, modifier = Modifier.size(48.dp)) { Text("x") }
                FeatureSpotlight(
                    targets = listOf(target(Rect(100f, 300f, 200f, 400f), 4)),
                    onComplete = {},
                )
            }
        }

        composeRule.onNodeWithTag("spotlight_overlay").performTouchInput { click(Offset(5f, 5f)) }
        composeRule.waitForIdle()

        assertEquals(0, clicks)
    }

    @Test
    fun `bubble is below a top target and above a bottom target`() {
        // Robolectric default screen is far taller than 100px; pick bounds relative to it.
        val top = Rect(100f, 40f, 160f, 100f)
        var bottom = Rect(100f, 0f, 160f, 0f)
        var containerH = 0f

        setContentThemed {
            val h = androidx.compose.ui.platform.LocalConfiguration.current.screenHeightDp *
                androidx.compose.ui.platform.LocalDensity.current.density
            containerH = h
            bottom = Rect(100f, h - 120f, 160f, h - 60f)
            FeatureSpotlight(
                targets = listOf(target(top, 1), target(bottom, 4)),
                onComplete = {},
            )
        }

        val b1 = composeRule.onNodeWithTag("spotlight_bubble").fetchSemanticsNode().boundsInRoot
        assertTrue("bubble below top target", b1.top >= top.bottom)

        composeRule.onNodeWithText(str(R.string.tour_next)).performClick()
        composeRule.waitForIdle()
        val b2 = composeRule.onNodeWithTag("spotlight_bubble").fetchSemanticsNode().boundsInRoot
        assertTrue("bubble above bottom target (h=$containerH)", b2.bottom <= bottom.top)
    }

    @Test
    @Config(qualifiers = "ar")
    fun `spotlight renders RTL correctly for Arabic locale`() {
        setContentThemed {
            FeatureSpotlight(
                targets = listOf(target(Rect(100f, 100f, 200f, 200f), 1)),
                onComplete = {},
            )
        }

        composeRule.onNodeWithText(str(R.string.tour_step_1_drawer)).assertIsDisplayed()
        // Title renders localized (Arabic) and is the Arabic string, not the English fallback.
        composeRule.onNodeWithText(str(R.string.tour_step_1_title)).assertIsDisplayed()
        assertEquals("قائمتك", str(R.string.tour_step_1_title))
    }

    @Test
    fun `bubble stays on screen and arrow stays under a top-right target in RTL`() {
        var density = 1f
        var rootW = 0f
        val menuRtl = { w: Float -> Rect(w - 52f, 40f, w - 4f, 88f) }

        setContentThemed {
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
                density = LocalDensity.current.density
                val w = androidx.compose.ui.platform.LocalConfiguration.current.screenWidthDp * density
                rootW = w
                FeatureSpotlight(targets = listOf(target(menuRtl(w), 1)), onComplete = {})
            }
        }
        composeRule.waitForIdle()

        val m = 16f * density
        val bubble = composeRule.onNodeWithTag("spotlight_bubble").fetchSemanticsNode().boundsInRoot
        assertTrue("left ${bubble.left}", bubble.left >= m - 1f)
        assertTrue("right ${bubble.right} of $rootW", bubble.right <= rootW - m + 1f)

        val arrow = composeRule.onNodeWithTag("spotlight_arrow").fetchSemanticsNode().boundsInRoot
        val t = menuRtl(rootW)
        assertTrue(
            "arrow ${arrow.center.x} vs ${t.left}..${t.right}",
            arrow.center.x >= t.left - 4f && arrow.center.x <= t.right + 4f,
        )
    }
}
