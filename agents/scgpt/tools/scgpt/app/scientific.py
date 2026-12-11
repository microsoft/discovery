from scgpt.model import TransformerModel
from scgpt.tokenizer.gene_tokenizer import GeneVocab


def create_model():
    vocab = GeneVocab.from_dict({"<pad>": 0, "<cls>": 1,
                                **{f"synthetic_gene_{i}": i + 2 for i in range(16)}})
    return TransformerModel(ntoken=len(vocab), d_model=32, nhead=4,
                            d_hid=64, nlayers=1, vocab=vocab, dropout=0,
                            pad_value=0, use_fast_transformer=False)
