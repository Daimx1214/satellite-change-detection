"""Core analysis package: pure functions, no Streamlit imports.
Re-exports the Appendix B reference API so `import core; core.ndvi(...)` works."""
from .io import (read_bands, pixel_area_m2, open_metadata, read_raw, geographic_overlap,
                 sha256_bytes, sha256_file, write_geotiff, geotiff_bytes,
                 mask_to_geojson, geojson_bytes)
from .preprocess import (sentinel2_valid_mask, landsat_valid_mask, denoise_median,
                         denoise_gaussian, denoise_stack, normalize_radiometry,
                         sentinel2_reflectance, landsat_reflectance, generic_reflectance,
                         to_reflectance, mask_breakdown_scl, mask_breakdown_qa,
                         apply_valid_mask)
from .registration import (reproject_to_reference, reproject_array_to_reference,
                           to_uint8, register_orb, register_affine, register_ecc,
                           matched_points, warp, warp_stack, grids_aligned, common_crop,
                           register_with_stats)
from .enhance import (clahe_rgb, gamma_correct, brightness_contrast, unsharp,
                      white_balance, composite, enhance_rgb, downsample_display)
from .indices import (_nd, ndvi, ndwi, mndwi, ndbi, exg, vari, bui,
                      water_mask, builtup_mask, index_means)
from .change import (change_magnitude, difference_magnitude, ratio_magnitude,
                     threshold_change, clean_mask, component_stats, grid_change_percent)
from .classify import (classify_changes, add_other_change, class_map_rgb,
                       overlay_classes, outline_mask, hex_to_rgb, CLASS_NAMES, CLASS_COLORS)
from .stats import change_stats, class_area_table, gain_loss_stats, magnitude_stats, format_percent
from .evaluate import evaluate, confusion_counts, metrics_from_counts, micro_macro
from .report import build_report, compute_warnings, exec_summary_sentences, LIMITATIONS

__all__ = [n for n in dir() if not n.startswith("__")]
