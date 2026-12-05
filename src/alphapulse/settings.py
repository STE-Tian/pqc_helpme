from decimal import Decimal
from pathlib import Path
from typing import Literal
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    trading_mode: Literal["PAPER", "BACKTEST", "DEMO", "LIVE"] = "PAPER"
    data_dir: Path = Path("data")
    database_url: str = "sqlite:///data/local.db"
    binance_api_key: SecretStr = SecretStr("")
    binance_api_secret: SecretStr = SecretStr("")
    live_enabled: bool = False
    live_max_notional_usd: Decimal = Decimal("0")
    live_max_order_usd: Decimal = Decimal("25")
    paper_initial_usd: Decimal = Decimal("1400")
    paper_stock_cash_usd: Decimal = Decimal("700")
    paper_spot_cash_usd: Decimal = Decimal("700")
    btc_history_days: int = 730
    auto_bootstrap: bool = True
    dashboard_password: SecretStr = SecretStr("")
    ai_enabled: bool = False
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = ""
    stock_history_provider: str = "none"
    stock_history_api_key: SecretStr = SecretStr("")
    stock_history_import_dir: Path = Path("data/import/stocks")
    @model_validator(mode="after")
    def validate_budget(self):
        if self.paper_initial_usd != self.paper_stock_cash_usd + self.paper_spot_cash_usd:
            raise ValueError("模拟两钱包资金之和必须等于初始资金")
        if min(self.paper_spot_cash_usd, self.paper_stock_cash_usd) < 0:
            raise ValueError("资金不得为负")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self
