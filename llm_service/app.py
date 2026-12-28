"""Run from the repo root: python -m llm_service.app"""
import hmac
import os

import torch
from flask import Flask, jsonify, request
from transformers import AutoModelForCausalLM, AutoTokenizer

from incident_text import messages

MODEL = os.environ.get("LLM_MODEL", "Qwen/Qwen2.5-1.5B-Instruct")
ADAPTER = os.environ.get("LLM_ADAPTER")  # folder written by research/train_lora.py
KEY = os.environ.get("LLM_SERVICE_KEY", "")


def load(adapter=None):
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype="auto")
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter)
    model.to("cuda" if torch.cuda.is_available() else "cpu").eval()
    return tokenizer, model


def generate(tokenizer, model, facts):
    inputs = tokenizer.apply_chat_template(
        messages(facts), add_generation_prompt=True, return_tensors="pt", return_dict=True
    ).to(model.device)
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=120, do_sample=False)
    return tokenizer.decode(out[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()


if __name__ == "__main__":
    tokenizer, model = load(ADAPTER)
    app = Flask(__name__)

    @app.post("/generate")
    def handle():
        if KEY and not hmac.compare_digest(request.headers.get("X-Service-Key", "").encode(), KEY.encode()):
            return jsonify({"error": "unauthorised"}), 401
        return jsonify({"text": generate(tokenizer, model, request.get_json()),
                        "model": "lora" if ADAPTER else "base"})

    app.run(port=int(os.environ.get("PORT", "5001")))
