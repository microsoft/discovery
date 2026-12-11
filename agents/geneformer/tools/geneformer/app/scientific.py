from transformers import BertConfig, BertForMaskedLM


def create_model():
    return BertForMaskedLM(BertConfig(vocab_size=64, hidden_size=32,
                                     num_hidden_layers=1, num_attention_heads=4,
                                     intermediate_size=64, max_position_embeddings=32,
                                     pad_token_id=0, output_hidden_states=True,
                                     hidden_dropout_prob=0, attention_probs_dropout_prob=0))
