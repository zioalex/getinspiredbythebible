package org.voxquieta.app.components

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import coil3.request.ErrorResult
import coil3.request.ImageRequest
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketTimeoutException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.voxquieta.app.presentation.components.ImagesBlockedException
import org.voxquieta.app.presentation.components.blockedImageLoader

/** BITB-485: the loader used for answers fails an http image request without connecting. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = android.app.Application::class)
class BlockedImageLoaderTest {

    @Test
    fun `an http image request yields an error and never reaches the server`() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { server ->
            server.soTimeout = 500
            val request = ImageRequest.Builder(context)
                .data("http://127.0.0.1:${server.localPort}/p.png")
                .build()

            val result = runBlocking { blockedImageLoader(context).execute(request) }

            assertTrue(result is ErrorResult)
            assertTrue((result as ErrorResult).throwable is ImagesBlockedException)
            // A connection would be waiting in the backlog.
            assertThrows(SocketTimeoutException::class.java) { server.accept() }
        }
    }
}
