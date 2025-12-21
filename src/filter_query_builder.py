"""
フィルタクエリビルダーモジュール

メタデータフィルタのクエリを構築するための機能を提供します。
"""

import logging
from typing import Dict, Any, List, Union
import json


class FilterQueryBuilder:
    """
    フィルタクエリビルダークラス
    
    基本的なメタデータフィルタクエリを構築します。
    
    サポートされる演算子:
    - eq: 完全一致（デフォルト）
    - gt, gte: より大きい、以上
    - lt, lte: より小さい、以下
    - in: 複数値マッチ
    - contains: 部分一致（文字列）
    
    Attributes:
        logger: ロガー
    """
    
    # サポートされる演算子とSQL演算子のマッピング
    OPERATORS = {
        "eq": "=",
        "gt": ">",
        "gte": ">=",
        "lt": "<",
        "lte": "<=",
        "contains": "ILIKE"
    }
    
    # 特別な処理が必要な演算子
    SPECIAL_OPERATORS = {"in", "contains"}
    
    def __init__(self):
        """
        FilterQueryBuilderのコンストラクタ
        """
        self.logger = logging.getLogger("filter_query_builder")
        self.logger.setLevel(logging.INFO)
    
    def build_where_clause(self, filters: Dict[str, Any]) -> tuple[str, List[Any]]:
        """
        フィルタ辞書からWHERE句とパラメータを構築します。
        
        Args:
            filters: フィルタ辞書
                例: {
                    "organization": "3GPP",  # 短縮記法（完全一致）
                    "release": {"in": ["Rel-17", "Rel-18"]},  # 複数値マッチ
                    "title": {"contains": "MIMO"}  # 部分一致
                }
        
        Returns:
            tuple: (WHERE句の文字列, パラメータリスト)
        """
        if not filters:
            return "", []
        
        conditions = []
        params = []
        param_count = 0
        
        for field, operations in filters.items():
            if isinstance(operations, dict):
                # 辞書形式: {"operator": "value"}
                for operator, value in operations.items():
                    condition, field_params = self._build_condition(field, operator, value, param_count)
                    if condition:
                        conditions.append(condition)
                        params.extend(field_params)
                        param_count += len(field_params)
            else:
                # 短縮記法: "value" （完全一致として扱う）
                condition, field_params = self._build_condition(field, "eq", operations, param_count)
                if condition:
                    conditions.append(condition)
                    params.extend(field_params)
                    param_count += len(field_params)
        
        if not conditions:
            return "", []
        
        where_clause = "WHERE " + " AND ".join(conditions)
        self.logger.debug(f"構築されたWHERE句: {where_clause}, パラメータ: {params}")
        
        return where_clause, params
    
    def _build_condition(self, field: str, operator: str, value: Any, param_offset: int) -> tuple[str, List[Any]]:
        """
        単一の条件を構築します（内部メソッド）。
        
        Args:
            field: フィールド名
            operator: 演算子
            value: 値
            param_offset: パラメータのオフセット番号
            
        Returns:
            tuple: (条件文字列, パラメータリスト)
        """
        # 演算子の検証
        if operator not in self.OPERATORS and operator not in self.SPECIAL_OPERATORS:
            self.logger.warning(f"サポートされていない演算子 '{operator}' です。スキップします。")
            return "", []
        
        # フィールド名の処理
        if field in ["created_at", "updated_at"]:
            # 日時フィールドは直接参照
            sql_field = field
        else:
            # メタデータフィールドはJSONB内のキーとして処理
            sql_field = f"metadata->>'{field}'"
        
        # 演算子別の処理
        if operator == "in":
            return self._build_in_condition(sql_field, value, param_offset)
        elif operator == "contains":
            return self._build_contains_condition(sql_field, value, param_offset)
        else:
            return self._build_basic_condition(sql_field, operator, value, param_offset)
    
    def _build_in_condition(self, sql_field: str, values: List[Any], param_offset: int) -> tuple[str, List[Any]]:
        """
        IN演算子の条件を構築します。
        
        Args:
            sql_field: SQLフィールド名
            values: 値のリスト
            param_offset: パラメータのオフセット番号
            
        Returns:
            tuple: (条件文字列, パラメータリスト)
        """
        if not isinstance(values, list) or not values:
            self.logger.warning("IN演算子には空でないリストが必要です。スキップします。")
            return "", []
        
        # プレースホルダーを作成
        placeholders = []
        params = []
        
        for i, value in enumerate(values):
            placeholder = "%s"
            placeholders.append(placeholder)
            params.append(str(value))
        
        condition = f"{sql_field} IN ({', '.join(placeholders)})"
        return condition, params
    
    def _build_contains_condition(self, sql_field: str, value: Any, param_offset: int) -> tuple[str, List[Any]]:
        """
        CONTAINS演算子（部分一致）の条件を構築します。
        
        Args:
            sql_field: SQLフィールド名
            value: 検索値
            param_offset: パラメータのオフセット番号
            
        Returns:
            tuple: (条件文字列, パラメータリスト)
        """
        if not isinstance(value, str):
            self.logger.warning("CONTAINS演算子には文字列が必要です。スキップします。")
            return "", []
        
        placeholder = "%s"
        condition = f"{sql_field} ILIKE {placeholder}"
        # ILIKE用にワイルドカードを追加
        params = [f"%{value}%"]
        
        return condition, params
    
    def _build_basic_condition(self, sql_field: str, operator: str, value: Any, param_offset: int) -> tuple[str, List[Any]]:
        """
        基本演算子（eq, gt, gte, lt, lte）の条件を構築します。
        
        Args:
            sql_field: SQLフィールド名
            operator: 演算子
            value: 値
            param_offset: パラメータのオフセット番号
            
        Returns:
            tuple: (条件文字列, パラメータリスト)
        """
        sql_operator = self.OPERATORS[operator]
        placeholder = "%s"
        condition = f"{sql_field} {sql_operator} {placeholder}"
        params = [str(value)]
        
        return condition, params
    
    def validate_filters(self, filters: Dict[str, Any]) -> List[str]:
        """
        フィルタ辞書の構造を検証します。
        
        Args:
            filters: フィルタ辞書
            
        Returns:
            検証エラーメッセージのリスト（空の場合は正常）
        """
        errors = []
        
        if not isinstance(filters, dict):
            errors.append("フィルタは辞書である必要があります")
            return errors
        
        for field, operations in filters.items():
            if not isinstance(field, str) or not field:
                errors.append(f"フィールド名は空でない文字列である必要があります: {field}")
                continue
            
            if isinstance(operations, dict):
                # 辞書形式の検証
                for operator, value in operations.items():
                    if not isinstance(operator, str):
                        errors.append(f"演算子は文字列である必要があります: {operator}")
                        continue
                    
                    if operator not in self.OPERATORS and operator not in self.SPECIAL_OPERATORS:
                        errors.append(f"サポートされていない演算子です: {operator}")
                        continue
                    
                    # 演算子固有の検証
                    if operator == "in":
                        if not isinstance(value, list) or not value:
                            errors.append(f"IN演算子には空でないリストが必要です: {field}")
                    elif operator == "contains":
                        if not isinstance(value, str):
                            errors.append(f"CONTAINS演算子には文字列が必要です: {field}")
            elif operations is None:
                errors.append(f"フィールド '{field}' の値がnullです")
        
        return errors
    
    def get_supported_operators(self) -> Dict[str, str]:
        """
        サポートされている演算子の一覧を取得します。
        
        Returns:
            演算子名をキー、説明を値とする辞書
        """
        return {
            "eq": "完全一致（デフォルト）",
            "gt": "より大きい",
            "gte": "以上",
            "lt": "より小さい", 
            "lte": "以下",
            "in": "複数値マッチ（リスト）",
            "contains": "部分一致（文字列）"
        }
    
    def build_example_filters(self) -> Dict[str, Any]:
        """
        フィルタの使用例を生成します。
        
        Returns:
            フィルタの例辞書
        """
        return {
            "organization": "3GPP",  # 短縮記法（完全一致）
            "release": {"in": ["Rel-17", "Rel-18"]},  # 複数値マッチ
            "title": {"contains": "MIMO"},  # 部分一致
            "version": {"gte": "1.0"},  # 以上
            "priority": {"lt": "5"}  # より小さい
        }