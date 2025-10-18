import platform

try:
	from Cocoa import (
		NSApp,
		NSVisualEffectView,
		NSVisualEffectMaterialSidebar,
		NSVisualEffectBlendingModeBehindWindow,
		NSAppearanceNameVibrantLight,
	)
except Exception:  # pragma: no cover
	NSApp = None


def apply_vibrancy_safe() -> None:
	"""Apply a light vibrancy effect to the main window content (best-effort).

	No-op on non-macOS or when PyObjC is unavailable.
	"""
	if platform.system().lower() != "darwin":
		return
	if NSApp is None:
		return
	try:
		app = NSApp()
		window = app.mainWindow() or app.keyWindow()
		if not window:
			return
		content_view = window.contentView()
		frame = content_view.bounds()

		v = NSVisualEffectView.alloc().initWithFrame_(frame)
		v.setMaterial_(NSVisualEffectMaterialSidebar)
		v.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
		v.setState_(1)  # NSVisualEffectStateActive
		# Optional: vibrant light appearance
		try:
			v.setAppearance_(NSAppearanceNameVibrantLight)
		except Exception:
			pass

		content_view.addSubview_positioned_relativeTo_(v, 0, None)
		v.setAutoresizingMask_(0x1 | 0x2 | 0x20 | 0x10)  # flexible width/height
	except Exception:
		# Best-effort only
		return

