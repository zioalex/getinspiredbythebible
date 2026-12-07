package org.voxquieta.app.presentation.components

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.absoluteOffset
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.AbsoluteAlignment
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathOperation
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import org.voxquieta.app.R
import kotlin.math.roundToInt

/**
 * Target for a single spotlight step.
 *
 * @param bounds The bounds of the target element in window coordinates (Compose Rect).
 * @param titleRes String resource ID for the bold per-step title (BITB-385).
 * @param captionRes String resource ID for the caption text.
 */
data class SpotlightTarget(
    val bounds: Rect,
    val titleRes: Int,
    val captionRes: Int,
)

private val HolePadding = 8.dp
private val HoleCornerRadius = 16.dp
private val BubbleMargin = 16.dp
private val BubbleGap = 12.dp
private val BubbleMaxWidth = 360.dp
private val BubbleCornerRadius = 18.dp
private val ArrowEdgeInset = 12.dp
private val ArrowWidth = 16.dp
private val ArrowHeight = 8.dp

/**
 * Composable overlay that renders a coach-mark / feature spotlight tour.
 *
 * Shows a modal scrim with a hole around the current target and one bubble anchored to it,
 * holding the step indicator, title, caption and Skip/Next/Done controls (BITB-385). The
 * overlay must be composed above everything else (including the navigation drawer). System
 * Back skips the tour.
 *
 * @param targets List of [SpotlightTarget] in order (typically 4), in window coordinates.
 * @param onComplete Called when Done/Skip/Back is used or Next on the last step.
 * @param onStepChange Called when the step changes.
 */
@Composable
fun FeatureSpotlight(
    targets: List<SpotlightTarget>,
    onComplete: () -> Unit,
    onStepChange: (Int) -> Unit = {},
) {
    require(targets.isNotEmpty()) { "FeatureSpotlight requires at least one target" }

    var currentStep by rememberSaveable { mutableStateOf(0) }
    val step = currentStep.coerceIn(0, targets.size - 1)
    val currentTarget = targets[step]

    LaunchedEffect(step) { onStepChange(step) }

    BackHandler(onBack = onComplete)

    val scrimColor = MaterialTheme.colorScheme.surfaceContainerHighest.copy(alpha = 0.92f)
    val density = LocalDensity.current
    val holePaddingPx = with(density) { HolePadding.toPx() }
    val holeCornerRadiusPx = with(density) { HoleCornerRadius.toPx() }

    // Window position of the overlay, so window-coordinate target bounds become overlay-local.
    var overlayOrigin by remember { mutableStateOf(Offset.Zero) }
    val localBounds = currentTarget.bounds.translate(-overlayOrigin.x, -overlayOrigin.y)

    val holePath = remember(localBounds, holePaddingPx, holeCornerRadiusPx) {
        Path().apply {
            addRoundRect(
                RoundRect(
                    left = localBounds.left - holePaddingPx,
                    top = localBounds.top - holePaddingPx,
                    right = localBounds.right + holePaddingPx,
                    bottom = localBounds.bottom + holePaddingPx,
                    cornerRadius = CornerRadius(holeCornerRadiusPx, holeCornerRadiusPx),
                )
            )
        }
    }

    BoxWithConstraints(
        // Absolute (not Start) alignment: placement is in absolute window px, so RTL must not
        // flip the origin.
        contentAlignment = AbsoluteAlignment.TopLeft,
        modifier = Modifier
            .fillMaxSize()
            .testTag("spotlight_overlay")
            .onGloballyPositioned { overlayOrigin = it.positionInWindow() }
            .drawBehind {
                // Full-screen rect minus the hole = the dimmed scrim.
                val screenPath = Path().apply { addRect(Rect(0f, 0f, size.width, size.height)) }
                val scrimPath = Path()
                scrimPath.op(screenPath, holePath, PathOperation.Difference)
                drawPath(path = scrimPath, color = scrimColor)
            }
            // Modal scrim: swallow taps so nothing underneath reacts.
            .pointerInput(Unit) { detectTapGestures { } },
    ) {
        val containerWidth = with(density) { maxWidth.toPx() }
        val containerHeight = with(density) { maxHeight.toPx() }
        val topInset = WindowInsets.systemBars.getTop(density).toFloat()
        val bottomInset = WindowInsets.systemBars.getBottom(density).toFloat()

        // Keyed to the step so an above-bubble never uses the previous step's height.
        var bubbleHeightPx by remember(step) { mutableStateOf(0) }

        val placement = computeBubblePlacement(
            target = localBounds,
            containerWidth = containerWidth,
            containerHeight = containerHeight,
            bubbleHeight = bubbleHeightPx.toFloat(),
            holePadding = holePaddingPx,
            margin = with(density) { BubbleMargin.toPx() },
            gap = with(density) { (ArrowHeight + 4.dp).toPx() },
            maxBubbleWidth = with(density) { BubbleMaxWidth.toPx() },
            arrowHalfWidth = with(density) { (ArrowWidth / 2).toPx() },
            arrowEdgeInset = with(density) { ArrowEdgeInset.toPx() },
            topInset = topInset,
            bottomInset = bottomInset,
        )

        SpotlightBubble(
            target = currentTarget,
            placement = placement,
            step = step,
            totalSteps = targets.size,
            measured = bubbleHeightPx > 0,
            onHeightChanged = { bubbleHeightPx = it },
            onNext = {
                if (step < targets.size - 1) currentStep = step + 1 else onComplete()
            },
            onSkip = onComplete,
        )
    }
}

@Composable
private fun SpotlightBubble(
    target: SpotlightTarget,
    placement: BubblePlacement,
    step: Int,
    totalSteps: Int,
    measured: Boolean,
    onHeightChanged: (Int) -> Unit,
    onNext: () -> Unit,
    onSkip: () -> Unit,
) {
    val density = LocalDensity.current
    val surfaceColor = MaterialTheme.colorScheme.surface
    val isLastStep = step == totalSteps - 1
    val arrowWidthPx = with(density) { ArrowWidth.toPx() }
    val arrowHeightPx = with(density) { ArrowHeight.toPx() }
    val widthDp = with(density) { placement.width.toDp() }

    // absoluteOffset: bounds are absolute window coordinates, so the bubble must not mirror in
    // RTL (the arrow must stay under the mirrored icon).
    Box(
        modifier = Modifier
            .absoluteOffset { IntOffset(placement.left.roundToInt(), placement.top.roundToInt()) }
            .width(widthDp)
            .onSizeChanged { onHeightChanged(it.height) }
            .graphicsLayer { alpha = if (measured) 1f else 0f }
            .testTag("spotlight_bubble"),
    ) {
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(BubbleCornerRadius),
            color = surfaceColor,
            shadowElevation = 8.dp,
        ) {
            Column(
                modifier = Modifier
                    .padding(16.dp)
                    .semantics { liveRegion = LiveRegionMode.Polite },
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    repeat(totalSteps) { index ->
                        val active = index == step
                        Box(
                            modifier = Modifier
                                .padding(end = 4.dp)
                                .size(width = if (active) 20.dp else 8.dp, height = 8.dp)
                                .background(
                                    color = if (active) {
                                        MaterialTheme.colorScheme.primary
                                    } else {
                                        MaterialTheme.colorScheme.outlineVariant
                                    },
                                    shape = CircleShape,
                                ),
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    Text(
                        text = stringResource(R.string.tour_step_indicator, step + 1, totalSteps),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }

                Text(
                    text = stringResource(target.titleRes),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .semantics { heading() }
                        .testTag("spotlight_title"),
                )

                Text(
                    text = stringResource(target.captionRes),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    if (!isLastStep) {
                        TextButton(
                            onClick = onSkip,
                            modifier = Modifier.heightIn(min = 48.dp),
                            colors = ButtonDefaults.textButtonColors(
                                contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                            ),
                        ) {
                            Text(
                                text = stringResource(R.string.tour_skip),
                                style = MaterialTheme.typography.labelLarge,
                            )
                        }
                    } else {
                        Spacer(Modifier.width(0.dp))
                    }
                    Button(
                        onClick = onNext,
                        modifier = Modifier.heightIn(min = 48.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MaterialTheme.colorScheme.primary,
                            contentColor = MaterialTheme.colorScheme.onPrimary,
                        ),
                    ) {
                        Text(
                            text = stringResource(if (isLastStep) R.string.tour_done else R.string.tour_next),
                            style = MaterialTheme.typography.labelLarge,
                        )
                    }
                }
            }
        }

        // Arrow pointing at the target, in the surface colour so it merges with the bubble.
        Canvas(
            modifier = Modifier
                .align(if (placement.below) AbsoluteAlignment.TopLeft else AbsoluteAlignment.BottomLeft)
                .absoluteOffset {
                    // The arrow overhangs the bubble edge (children are not clipped) so the
                    // placement gap measures from the bubble body to the hole.
                    IntOffset(
                        (placement.arrowX - arrowWidthPx / 2f).roundToInt(),
                        if (placement.below) -arrowHeightPx.roundToInt() else arrowHeightPx.roundToInt(),
                    )
                }
                .size(ArrowWidth, ArrowHeight)
                .testTag("spotlight_arrow"),
        ) {
            val path = Path().apply {
                if (placement.below) {
                    moveTo(0f, arrowHeightPx)
                    lineTo(arrowWidthPx / 2f, 0f)
                    lineTo(arrowWidthPx, arrowHeightPx)
                } else {
                    moveTo(0f, 0f)
                    lineTo(arrowWidthPx / 2f, arrowHeightPx)
                    lineTo(arrowWidthPx, 0f)
                }
                close()
            }
            drawPath(path, surfaceColor)
        }
    }
}
