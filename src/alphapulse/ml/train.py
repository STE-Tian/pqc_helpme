import json,hashlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import log_loss
from lightgbm import LGBMClassifier,LGBMRegressor
from ..adapters.history import load
from ..backtest.engine import run

FEATURES=["r24","r7d","r1h","rsi","atr","rvol","buy_ratio"]

def labels(events,bars):
    times=bars.open_time.to_numpy(); rows=[]
    for ev in events:
        start=np.searchsorted(times,ev["signal_time"])
        if start>=len(bars): continue
        window=bars.iloc[start:start+240]
        if len(window)<240 or np.any(np.diff(window.open_time)!=60000): continue
        entry=float(window.iloc[0].open); distance=max(.02,min(.04,1.5*ev["atr"]/entry))
        label=2; gross=float(window.iloc[-1].close)/entry-1; ambiguous=False; end=int(window.iloc[-1].open_time)+60000
        for b in window.itertuples():
            lower=b.low<=entry*(1-distance); upper=b.high>=entry*1.04
            if lower or upper:
                ambiguous=lower and upper; label=1 if lower else 0
                gross=min(b.open,entry*(1-distance))/entry-1 if lower else .04
                end=int(b.open_time)+60000; break
        if all(np.isfinite(ev[k]) for k in FEATURES): rows.append({**ev,"label":label,"gross":gross,"net":gross-.003,"label_end":end,"ambiguous":ambiguous})
    return pd.DataFrame(rows)

def train_model(settings,strategy):
    out=settings.data_dir/"models"; out.mkdir(exist_ok=True)
    report={"strategy":strategy,"status":"REJECTED","qualified":False,"folds":[],"reason":[]}
    if strategy!="btc_reversal":
        report["reason"]=["STOCK_POINT_IN_TIME_FEATURES_NOT_AVAILABLE"]
    else:
        frame=load(settings); _,_,_,events=run(frame)
        dataset=labels(events,frame.to_pandas()); report["candidate_count"]=len(dataset)
        dataset.to_csv(out/f"{strategy}-dataset.csv",index=False)
        if len(dataset)<600:
            report["reason"].append("MINIMUM_500_TRAIN_100_OOS_NOT_MET")
        if len(dataset):
            report["class_counts"]={str(k):int(v) for k,v in dataset.label.value_counts().items()}
            # A diagnostic fit is allowed below promotion thresholds, clearly segregated.
            a,b=int(len(dataset)*.6),int(len(dataset)*.8)
            diagnostic_train=dataset.iloc[:a]; diagnostic_test=dataset.iloc[b:]
            diagnostic_train=diagnostic_train[diagnostic_train.label_end<diagnostic_test.signal_time.min()-240*60000]
            if len(diagnostic_train)>=30 and len(diagnostic_test)>=10 and diagnostic_train.label.nunique()==3:
                classifier=LGBMClassifier(n_estimators=50,num_leaves=5,max_depth=3,min_child_samples=10,random_state=42,verbosity=-1).fit(diagnostic_train[FEATURES],diagnostic_train.label)
                logistic=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,random_state=42)).fit(diagnostic_train[FEATURES],diagnostic_train.label)
                regressor=LGBMRegressor(n_estimators=50,num_leaves=5,max_depth=3,min_child_samples=10,random_state=42,verbosity=-1).fit(diagnostic_train[FEATURES],diagnostic_train.net)
                probabilities=classifier.predict_proba(diagnostic_test[FEATURES])
                classifier.booster_.save_model(str(out/f"{strategy}-diagnostic.txt"))
                regressor.booster_.save_model(str(out/f"{strategy}-diagnostic-regression.txt"))
                report["diagnostic_only"]={"status":"REJECTED_FOR_PRODUCTION","train_samples":len(diagnostic_train),"test_samples":len(diagnostic_test),"lightgbm_log_loss":float(log_loss(diagnostic_test.label,probabilities,labels=[0,1,2])),"logistic_log_loss":float(log_loss(diagnostic_test.label,logistic.predict_proba(diagnostic_test[FEATURES]),labels=[0,1,2])),"net_return_regression_mae":float(np.mean(np.abs(regressor.predict(diagnostic_test[FEATURES])-diagnostic_test.net))),"calibration":"NOT_QUALIFIED_INSUFFICIENT_SAMPLE","artifact_sha256":hashlib.sha256((out/f"{strategy}-diagnostic.txt").read_bytes()).hexdigest()}
            first=int(frame["open_time"].min()); last=int(frame["open_time"].max()); day=86400000
            split=first+180*day
            while split+60*day<=last:
                train=dataset[(dataset.signal_time<split-240*60000)&(dataset.label_end<split)]
                valid=dataset[(dataset.signal_time>=split)&(dataset.label_end<split+30*day-240*60000)]
                test=dataset[(dataset.signal_time>=split+30*day)&(dataset.label_end<split+60*day)]
                if len(train)>=500 and len(test)>=100 and len(valid)>=50 and train.label.nunique()==3 and valid.label.nunique()==3:
                    # Calibration is fit only on the validation fold.
                    from sklearn.calibration import CalibratedClassifierCV
                    from sklearn.frozen import FrozenEstimator
                    baseline=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,random_state=42)).fit(train[FEATURES],train.label)
                    model=LGBMClassifier(n_estimators=100,max_depth=3,num_leaves=7,random_state=42,verbosity=-1).fit(train[FEATURES],train.label)
                    calibrated=CalibratedClassifierCV(FrozenEstimator(model),method="sigmoid").fit(valid[FEATURES],valid.label)
                    p=calibrated.predict_proba(test[FEATURES]); basep=baseline.predict_proba(test[FEATURES])
                    reg=LGBMRegressor(n_estimators=100,max_depth=3,num_leaves=7,random_state=42,verbosity=-1).fit(train[FEATURES],train.net)
                    means=train.groupby("label").gross.mean().reindex([0,1,2]).to_numpy(); ev=p@means-.003
                    fold={"train":len(train),"validation":len(valid),"test":len(test),"test_start":int(test.signal_time.min()),"log_loss":float(log_loss(test.label,p,labels=[0,1,2])),"baseline_log_loss":float(log_loss(test.label,basep,labels=[0,1,2])),"brier":float(np.mean(np.sum((p-np.eye(3)[test.label])**2,axis=1))),"selected_mean_net":float(test.net[ev>.002].mean()) if (ev>.002).any() else None,"ambiguities":int(test.ambiguous.sum())}
                    report["folds"].append(fold)
                    model.booster_.save_model(str(out/f"{strategy}-{split}.txt"))
                    reg.booster_.save_model(str(out/f"{strategy}-{split}-regression.txt"))
                split+=30*day
            if len(report["folds"])<3: report["reason"].append("THREE_VALID_ROLLING_FOLDS_NOT_MET")
        report["reason"].append("PORTFOLIO_INCREMENT_AND_FORWARD_PAPER_QUALIFICATION_REQUIRED")
    report["feature_schema_sha256"]=hashlib.sha256(json.dumps(FEATURES).encode()).hexdigest()
    (out/f"{strategy}.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    return report
