# BTC 模型卡

状态：REJECTED。仅研究诊断，不提供生产推断。

特征使用闭合历史与确认后pivot；事件三分类；标签下一可交易bar入场。诊断使用最后20%事件测试，训练标签跨界清除；正式180/30/30天三折未达到最低样本。没有新闻回填。类别不平衡明显，模型分数不可用作盈利概率承诺。

```json
{
  "strategy": "btc_reversal",
  "status": "REJECTED",
  "qualified": false,
  "folds": [],
  "reason": [
    "MINIMUM_500_TRAIN_100_OOS_NOT_MET",
    "THREE_VALID_ROLLING_FOLDS_NOT_MET",
    "PORTFOLIO_INCREMENT_AND_FORWARD_PAPER_QUALIFICATION_REQUIRED"
  ],
  "candidate_count": 214,
  "class_counts": {
    "2": 188,
    "1": 21,
    "0": 5
  },
  "diagnostic_only": {
    "status": "REJECTED_FOR_PRODUCTION",
    "train_samples": 128,
    "test_samples": 43,
    "lightgbm_log_loss": 0.20974091156620872,
    "logistic_log_loss": 0.21035742421970324,
    "net_return_regression_mae": 0.006159463420655315,
    "calibration": "NOT_QUALIFIED_INSUFFICIENT_SAMPLE",
    "artifact_sha256": "59103e2007fbc26fe63613a9bfc73f83fa125b48d5155db6cb15a2771bc12d01"
  },
  "feature_schema_sha256": "a564b729405caf6ae2066b6d01fee47c56eed78002138d6075295d4953b1f2ee"
}
```
