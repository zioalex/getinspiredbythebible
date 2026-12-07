package org.voxquieta.app.presentation.components

import androidx.compose.ui.geometry.Rect

/**
 * Where to draw a tour bubble (BITB-385). All values are in px, in the overlay's local
 * coordinate space.
 *
 * @property left Bubble left edge.
 * @property top Bubble top edge.
 * @property width Bubble width.
 * @property arrowX Arrow centre x, relative to [left].
 * @property below True when the bubble sits below the target (arrow on the bubble's top edge).
 */
data class BubblePlacement(
    val left: Float,
    val top: Float,
    val width: Float,
    val arrowX: Float,
    val below: Boolean,
)

/**
 * Pure placement of a tour bubble next to its [target] (BITB-385).
 *
 * - A target in the top half of the container gets a bubble below it; otherwise above it.
 * - The bubble does not overlap the hole (target grown by [holePadding]); [gap] must leave room
 *   for the arrow. Exception: in a container too short to fit the bubble beside the hole
 *   (e.g. a landscape phone), staying on screen wins and the bubble may cover the hole.
 * - Horizontally the bubble is clamped inside [margin]; only the arrow slides to stay under the
 *   target, kept [arrowEdgeInset] + [arrowHalfWidth] away from the bubble's side edges.
 * - Vertically the bubble stays between [topInset] + [margin] and the bottom inset + [margin]
 *   (below- and above-bubbles alike); if both cannot hold, the top bound wins.
 *
 * Degenerate inputs (container narrower than 2 * margin, bubbleHeight 0 before first measure)
 * never throw.
 */
fun computeBubblePlacement(
    target: Rect,
    containerWidth: Float,
    containerHeight: Float,
    bubbleHeight: Float,
    holePadding: Float,
    margin: Float,
    gap: Float,
    maxBubbleWidth: Float,
    arrowHalfWidth: Float,
    arrowEdgeInset: Float,
    topInset: Float,
    bottomInset: Float,
): BubblePlacement {
    val below = target.center.y < containerHeight / 2f
    val width = minOf(containerWidth - 2f * margin, maxBubbleWidth).coerceAtLeast(0f)

    val minLeft = margin
    val maxLeft = containerWidth - margin - width
    val left = if (maxLeft < minLeft) margin else (target.center.x - width / 2f).coerceIn(minLeft, maxLeft)

    val minArrow = arrowEdgeInset + arrowHalfWidth
    val maxArrow = width - arrowEdgeInset - arrowHalfWidth
    val arrowX = if (maxArrow < minArrow) width / 2f else (target.center.x - left).coerceIn(minArrow, maxArrow)

    val minTop = topInset + margin
    val rawTop = if (below) {
        minOf(
            maxOf(target.bottom + holePadding + gap, minTop),
            containerHeight - bottomInset - margin - bubbleHeight,
        )
    } else {
        minOf(
            target.top - holePadding - gap - bubbleHeight,
            containerHeight - bottomInset - margin - bubbleHeight,
        )
    }
    return BubblePlacement(left, rawTop.coerceAtLeast(minTop), width, arrowX, below)
}
