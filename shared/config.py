"""Centralized business configuration for Milk Products B2B & B2C App."""

import os


class Settings:
    APP_NAME: str = "Milk Products B2B & B2C Application"
    APP_VERSION: str = "1.0.0"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-milk-app-secret-key-change-in-prod")
    OTP_EXPIRY_MINUTES: int = 10
    SUBSCRIPTION_CUTOFF_HOUR: int = 22
    MIN_B2C_ORDER_AMOUNT: float = 50.0
    COLD_CHAIN_MAX_TEMP_C: float = 6.0
    B2B_APPROVAL_THRESHOLD: float = 10000.0
    RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "dev-razorpay-webhook-secret")


settings = Settings()
