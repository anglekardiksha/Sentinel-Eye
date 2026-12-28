"""python -m research.train_lora   (use a GPU, e.g. Colab T4)"""
import json

from peft import LoraConfig, get_peft_model
from transformers import Trainer, TrainingArguments

from incident_text import messages
from llm_service.app import load

tokenizer, model = load()
model = get_peft_model(model, LoraConfig(
    r=8, lora_alpha=16, lora_dropout=0.05, task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj"]))
model.print_trainable_parameters()

data = []
for line in open("research/train.jsonl"):
    row = json.loads(line)
    if not row["reference"].strip():
        continue
    prompt = tokenizer.apply_chat_template(messages(row["facts"]), add_generation_prompt=True, tokenize=False)
    p = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    a = tokenizer(row["reference"], add_special_tokens=False)["input_ids"] + [tokenizer.eos_token_id]
    data.append({"input_ids": p + a, "attention_mask": [1] * len(p + a), "labels": [-100] * len(p) + a})
if not data:
    raise SystemExit("Write reference summaries in research/train.jsonl first.")

args = TrainingArguments("research/out", num_train_epochs=3, per_device_train_batch_size=1,
                         learning_rate=2e-4, logging_steps=10, save_strategy="no", report_to="none")
Trainer(model=model, args=args, train_dataset=data,
        data_collator=lambda x: {k: __import__("torch").tensor([x[0][k]]) for k in x[0]}).train()
model.save_pretrained("research/adapter")
