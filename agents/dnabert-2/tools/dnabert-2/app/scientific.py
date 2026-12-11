from transformers import AutoConfig, AutoModel, AutoTokenizer
from native_adapter import ADAPTER_ROOT, verify_adapter


def load_model():
    verify_adapter()
    config = AutoConfig.from_pretrained(ADAPTER_ROOT, trust_remote_code=True, local_files_only=True)
    model, info = AutoModel.from_pretrained(ADAPTER_ROOT, config=config, trust_remote_code=True,
                                          local_files_only=True, add_pooling_layer=False,
                                          output_loading_info=True)
    if info["missing_keys"] or info.get("mismatched_keys") or info.get("error_msgs"):
        raise RuntimeError(f"Incomplete pretrained encoder load: {info}")
    tokenizer = AutoTokenizer.from_pretrained(ADAPTER_ROOT, trust_remote_code=True, local_files_only=True)
    return model.eval(), tokenizer
