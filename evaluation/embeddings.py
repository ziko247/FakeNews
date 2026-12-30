import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer


MODEL = "intfloat/multilingual-e5-small"
REVISION = "ccc66d3bcd826f577e26b9a4072cc5fe3a7ad6a3"
WEIGHTS = "onnx/model_qint8_avx512_vnni.onnx"


def encode(model, tokenizer, texts):
    batch = tokenizer.encode_batch(texts)
    ids = np.array([item.ids for item in batch], dtype=np.int64)
    mask = np.array([item.attention_mask for item in batch], dtype=np.int64)
    hidden, = model.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})
    pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)


def rank(corpus):
    tokenizer = Tokenizer.from_file(hf_hub_download(MODEL, "onnx/tokenizer.json", revision=REVISION))
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    tokenizer.enable_truncation(max_length=512)
    model = ort.InferenceSession(hf_hub_download(MODEL, WEIGHTS, revision=REVISION),
                                 providers=["CPUExecutionProvider"])

    # Réglage sur deux événements fictifs, deux reformulations et deux sujets absents.
    calibration = encode(model, tokenizer, [
        "passage: Une bibliothèque municipale ouvre à Tanger dans le quartier du port.",
        "passage: Une compétition de natation se déroule à Lyon dans une piscine couverte.",
        "query: Où ouvre la nouvelle bibliothèque de Tanger ?",
        "query: Indoor swimming competition in Lyon",
        "query: Prévisions météo pour la semaine prochaine",
        "query: A new telescope discovers a planet",
    ])
    scores = calibration[2:] @ calibration[:2].T
    threshold = float((scores[:2].diagonal().min() + scores[2:].max()) / 2)

    events = corpus["events"]
    passages = ["passage: " + " ".join([e["title"], e.get("location", {}).get("city", ""), e["summary"],
                                       e.get("search_titles", "")]).rstrip()
                for e in events]
    vectors = encode(model, tokenizer, passages + ["query: " + q["text"] for q in corpus["queries"]])
    similarities = vectors[len(events):] @ vectors[:len(events)].T
    results = [[(events[i]["id"], float(row[i])) for i in np.argsort(-row)[:3] if row[i] >= threshold]
               for row in similarities]
    return results, threshold
