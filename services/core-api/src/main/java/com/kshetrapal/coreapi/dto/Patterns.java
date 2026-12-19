package com.kshetrapal.coreapi.dto;

/** Validation patterns shared by request DTOs (kept consistent with the Python engine's schemas). */
public final class Patterns {

    public static final String PARCEL_ID = "^[A-Za-z0-9._:\\-]+$";
    public static final String PLACE_NAME = "^[\\p{L}\\p{M}0-9 .,'()\\-]+$";
    public static final String SOIL_TYPE = "^(ALLUVIAL|BLACK_COTTON|RED_LATERITE|ARID_SANDY)$";
    /** Crops the engine accepts as financed crops (FALLOW is not a financed crop). */
    public static final String FINANCED_CROP =
            "^(RICE|WHEAT|COTTON|SOYBEAN|MAIZE|GROUNDNUT|PIGEON_PEA|PEARL_MILLET|SORGHUM|MUSTARD|CHICKPEA)$";
    public static final String SEASON = "^(KHARIF_\\d{4}|RABI_\\d{4}_\\d{2})$";
    public static final String OFFICER_ID = "^[A-Za-z0-9._@\\-]+$";

    private Patterns() {
    }
}
