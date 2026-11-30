package de.mapcam.app

import android.Manifest
import android.content.ContentValues
import android.content.pm.PackageManager
import android.os.Bundle
import android.provider.MediaStore
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import de.mapcam.app.databinding.ActivityMainBinding
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.mylocation.GpsMyLocationProvider
import org.osmdroid.views.overlay.mylocation.MyLocationNewOverlay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var locationOverlay: MyLocationNewOverlay
    private var imageCapture: ImageCapture? = null

    private val permissions = arrayOf(
        Manifest.permission.CAMERA,
        Manifest.permission.ACCESS_FINE_LOCATION,
        Manifest.permission.ACCESS_COARSE_LOCATION,
    )

    private val permissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            if (allPermissionsGranted()) startAll()
            else Toast.makeText(this, R.string.permissions_needed, Toast.LENGTH_LONG).show()
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // osmdroid braucht einen User-Agent, sonst blockiert OSM die Kacheln
        Configuration.getInstance().apply {
            load(applicationContext, getSharedPreferences("osmdroid", MODE_PRIVATE))
            userAgentValue = packageName
        }

        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.map.apply {
            setTileSource(TileSourceFactory.MAPNIK)
            setMultiTouchControls(true)
            controller.setZoom(3.0)
        }

        binding.captureButton.setOnClickListener { takePhoto() }
        binding.recenterButton.setOnClickListener {
            if (::locationOverlay.isInitialized) {
                locationOverlay.enableFollowLocation()
                locationOverlay.myLocation?.let { binding.map.controller.animateTo(it) }
            }
        }

        if (allPermissionsGranted()) startAll() else permissionLauncher.launch(permissions)
    }

    private fun allPermissionsGranted() = permissions.all {
        ContextCompat.checkSelfPermission(this, it) == PackageManager.PERMISSION_GRANTED
    }

    private fun startAll() {
        if (!::locationOverlay.isInitialized) {
            locationOverlay = MyLocationNewOverlay(GpsMyLocationProvider(this), binding.map).apply {
                enableMyLocation()
                enableFollowLocation()
                runOnFirstFix {
                    runOnUiThread {
                        binding.map.controller.setZoom(17.0)
                        myLocation?.let { binding.map.controller.animateTo(it) }
                    }
                }
            }
            binding.map.overlays.add(locationOverlay)
        }
        startCamera()
    }

    private fun startCamera() {
        val providerFuture = ProcessCameraProvider.getInstance(this)
        providerFuture.addListener({
            val provider = providerFuture.get()
            val preview = Preview.Builder().build()
                .also { it.setSurfaceProvider(binding.preview.surfaceProvider) }
            imageCapture = ImageCapture.Builder().build()
            provider.unbindAll()
            provider.bindToLifecycle(
                this, CameraSelector.DEFAULT_BACK_CAMERA, preview, imageCapture
            )
        }, ContextCompat.getMainExecutor(this))
    }

    private fun takePhoto() {
        val capture = imageCapture ?: return
        val fix = if (::locationOverlay.isInitialized) locationOverlay.lastFix else null
        if (fix == null) Toast.makeText(this, R.string.no_fix, Toast.LENGTH_SHORT).show()

        val name = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.GERMANY).format(Date())
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "MapCam_$name")
            put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg")
            put(MediaStore.MediaColumns.RELATIVE_PATH, "Pictures/MapCam")
        }
        val options = ImageCapture.OutputFileOptions.Builder(
            contentResolver, MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values
        ).setMetadata(ImageCapture.Metadata().apply { location = fix }) // GPS in die EXIF-Daten
            .build()

        capture.takePicture(
            options,
            ContextCompat.getMainExecutor(this),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(result: ImageCapture.OutputFileResults) {
                    Toast.makeText(this@MainActivity, R.string.photo_saved, Toast.LENGTH_SHORT).show()
                    fix?.let { addPhotoMarker(GeoPoint(it), name) }
                }

                override fun onError(e: ImageCaptureException) {
                    Toast.makeText(this@MainActivity, R.string.photo_failed, Toast.LENGTH_LONG).show()
                }
            }
        )
    }

    /** Setzt eine Markierung auf die Karte, wo das Foto aufgenommen wurde. */
    private fun addPhotoMarker(point: GeoPoint, title: String) {
        val marker = Marker(binding.map).apply {
            position = point
            this.title = title
            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM)
        }
        binding.map.overlays.add(marker)
        binding.map.invalidate()
    }

    override fun onResume() {
        super.onResume()
        binding.map.onResume()
        if (::locationOverlay.isInitialized) locationOverlay.enableMyLocation()
    }

    override fun onPause() {
        super.onPause()
        binding.map.onPause()
        if (::locationOverlay.isInitialized) locationOverlay.disableMyLocation()
    }
}
