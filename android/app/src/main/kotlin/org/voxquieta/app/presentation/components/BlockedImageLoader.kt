package org.voxquieta.app.presentation.components

import android.content.Context
import coil3.ImageLoader
import coil3.intercept.Interceptor
import coil3.request.ErrorResult
import coil3.request.ImageResult

/**
 * A Coil loader that fails every request before any fetch (BITB-485): answers never load
 * outside images. With no result, the Markdown renderer shows the alt text.
 */
internal fun blockedImageLoader(context: Context): ImageLoader =
    ImageLoader.Builder(context.applicationContext)
        .components {
            add(
                object : Interceptor {
                    override suspend fun intercept(chain: Interceptor.Chain): ImageResult =
                        ErrorResult(
                            image = null,
                            request = chain.request,
                            throwable = ImagesBlockedException(),
                        )
                },
            )
        }
        .build()

internal class ImagesBlockedException : Exception("Images in answers are not loaded")
