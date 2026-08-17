# ====================== إعدادات البوت ======================
# لا تشارك هذا الملف أبداً

BOT_TOKEN = "8559869493:AAEBO9Xo8zBlywCD2k_Qld2Hrs2t-bsFN9U"
OWNER_ID = 505539464   # آيدي المطور (Dev)
DEVELOPER_USERNAME = ""  # يوزرك بدون @ لزر المطور — مثال: "Losevigarabot"

# حساب الميوزك (كول) — لا تشارك
API_ID = 32124169
API_HASH = "8aef3e31ee8c82748b2c3f49ced699a0"
NSFW_API_KEY = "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"  # ضع توكن HuggingFace: hf_... من https://huggingface.co/settings/tokens

SESSION_STRING = "1BJWap1sBuzy8a-oqFhc9DziRoTvi4CBhVSXSgsgAPHNkvnbM_zg0w70LhRL9iJiSouJ26froKMrShd7xLGsiZEtuNXdXA8LgxYru1U9SL5WlHVPAWH5dGuYLYscPENCHje5o9xJhQJBYxDjd4TKS7pXIcD0iB0CP-OBph2oOkxd0V2xNRTPCpMqCxLGy6CRXMRJnEt8M3EH0XC0olo78ZxWOBMyS-JkmSRHADBQ-Q2wF71rbDK_EF3ErgqW6BWNwmXoelV3RVvXpqjyHyPdcMWpgJvNH9g6A7YZlF-u3BZOgmqufSSqhKzq6l3spLXBgNc1AewZPNjyssIceXcdus4X0k16LVso="

# ====================== الرتب ======================
RANKS = {
    "dev":      {"name": "Dev🎖",      "level": 9, "emoji": "🎖"},
    "dev2":     {"name": "Dev²🎖",     "level": 8, "emoji": "🎖"},
    "myth_g":   {"name": "Myth🎖",     "level": 7, "emoji": "🎖"},
    "myth":     {"name": "Myth",        "level": 6, "emoji": ""},
    "owner_m":  {"name": "مالك اساسي",  "level": 5, "emoji": ""},
    "owner":    {"name": "مالك",        "level": 4, "emoji": ""},
    "manager":  {"name": "مدير",        "level": 3, "emoji": ""},
    "vip":      {"name": "مميز",        "level": 2, "emoji": ""},
    "member":   {"name": "عضو",         "level": 1, "emoji": ""},
}

PROMOTE_COMMANDS = {
    "d":      "dev",
    "dev":    "dev2",
    "my":     "myth_g",
    "m":      "myth",
    "مالك اساسي": "owner_m",
    "مالك":   "owner",
    "مدير":   "manager",
    "مميز":   "vip",
}

BAN_MIN_LEVEL = 8
MUTE_MIN_LEVEL = 3

