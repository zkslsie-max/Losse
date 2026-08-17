#!/usr/bin/env python3
"""ولّد SESSION_STRING لـ Pyrogram (ميوزك الكول)"""
from pyrogram import Client
from config import API_ID, API_HASH

print("سجل دخول بحساب الميوزك (مو البوت)")
with Client("gen_session", api_id=int(API_ID), api_hash=str(API_HASH), in_memory=True) as app:
    s = app.export_session_string()
    print("\nSESSION_STRING=\n")
    print(s)
    print("\nالصقه في config.py مكان SESSION_STRING")
