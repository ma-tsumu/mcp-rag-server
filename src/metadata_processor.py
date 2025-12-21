"""
メタデータ処理モジュール

YAML形式のメタデータ定義ファイルを読み込み、階層的なメタデータマージ機能を提供します。
"""

import logging
import os
from pathlib import Path
from typing import Dict, Any, Optional, List
import yaml


class MetadataProcessor:
    """
    メタデータ処理クラス
    
    .metadata.yamlファイルから階層的なメタデータを読み込み、
    ファイル固有のメタデータとマージする機能を提供します。
    
    Attributes:
        logger: ロガー
    """
    
    METADATA_FILE_NAME = ".metadata.yaml"
    
    def __init__(self):
        """
        MetadataProcessorのコンストラクタ
        """
        self.logger = logging.getLogger("metadata_processor")
        self.logger.setLevel(logging.INFO)
    
    def load_metadata_file(self, metadata_path: str) -> Dict[str, Any]:
        """
        メタデータファイルを読み込みます。
        
        Args:
            metadata_path: メタデータファイルのパス
            
        Returns:
            メタデータ辞書
            
        Raises:
            FileNotFoundError: ファイルが見つからない場合
            yaml.YAMLError: YAML解析エラーの場合
        """
        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            
            self.logger.info(f"メタデータファイル '{metadata_path}' を読み込みました")
            return data
            
        except FileNotFoundError:
            self.logger.warning(f"メタデータファイル '{metadata_path}' が見つかりません")
            raise
        except yaml.YAMLError as e:
            self.logger.error(f"メタデータファイル '{metadata_path}' のYAML解析に失敗しました: {str(e)}")
            raise
        except Exception as e:
            self.logger.error(f"メタデータファイル '{metadata_path}' の読み込み中にエラーが発生しました: {str(e)}")
            raise
    
    def collect_hierarchical_metadata(self, file_path: str, source_dir: str) -> Dict[str, Any]:
        """
        階層的なメタデータを収集します。
        
        Args:
            file_path: 対象ファイルのパス
            source_dir: ソースディレクトリのパス
            
        Returns:
            階層的にマージされたメタデータ
        """
        hierarchical_metadata = {}
        file_path_obj = Path(file_path)
        source_dir_obj = Path(source_dir)
        
        # ファイルがソースディレクトリ内にあることを確認
        try:
            relative_path = file_path_obj.relative_to(source_dir_obj)
        except ValueError:
            self.logger.warning(f"ファイル '{file_path}' はソースディレクトリ '{source_dir}' 外にあります")
            return hierarchical_metadata
        
        # ソースディレクトリから対象ファイルまでの全てのディレクトリパスを取得
        current_dir = source_dir_obj
        paths_to_check = [current_dir]
        
        for part in relative_path.parent.parts:
            current_dir = current_dir / part
            paths_to_check.append(current_dir)
        
        # 各ディレクトリの.metadata.yamlファイルを順番に読み込み、マージ
        for dir_path in paths_to_check:
            metadata_path = dir_path / self.METADATA_FILE_NAME
            
            if metadata_path.exists():
                try:
                    metadata_data = self.load_metadata_file(str(metadata_path))
                    
                    # フォルダレベルメタデータをマージ（深いマージ）
                    # metadata キーがある場合はそれを使用、ない場合は直接的な構造を使用
                    folder_metadata = metadata_data.get("metadata", {})
                    
                    # 直接的なメタデータフィールド（metadata キー外）も収集
                    direct_metadata = {k: v for k, v in metadata_data.items() 
                                     if k not in ["files", "metadata"] and not k.startswith("directory_")}
                    
                    # フォルダメタデータと直接メタデータをマージ
                    combined_folder_metadata = self._deep_merge(folder_metadata, direct_metadata)
                    
                    if combined_folder_metadata:
                        hierarchical_metadata = self._deep_merge(
                            hierarchical_metadata, 
                            combined_folder_metadata
                        )
                        self.logger.debug(f"ディレクトリ '{dir_path}' のメタデータをマージしました: {list(combined_folder_metadata.keys())}")
                    
                except Exception as e:
                    self.logger.error(f"ディレクトリ '{dir_path}' のメタデータ読み込みに失敗しました: {str(e)}")
                    # エラーが発生しても処理を続行
                    continue
        
        return hierarchical_metadata
    
    def get_file_specific_metadata(self, file_path: str, source_dir: str) -> Dict[str, Any]:
        """
        ファイル固有のメタデータを取得します。
        
        Args:
            file_path: 対象ファイルのパス
            source_dir: ソースディレクトリのパス
            
        Returns:
            ファイル固有のメタデータ
        """
        file_path_obj = Path(file_path)
        source_dir_obj = Path(source_dir)
        file_name = file_path_obj.name
        
        # ファイルがあるディレクトリの.metadata.yamlファイルを確認
        file_dir = file_path_obj.parent
        metadata_path = file_dir / self.METADATA_FILE_NAME
        
        if not metadata_path.exists():
            return {}
        
        try:
            metadata_data = self.load_metadata_file(str(metadata_path))
            
            # ファイル固有のメタデータを取得
            if "files" in metadata_data and file_name in metadata_data["files"]:
                file_metadata = metadata_data["files"][file_name]
                self.logger.debug(f"ファイル '{file_name}' 固有のメタデータを取得しました")
                return file_metadata
            
        except Exception as e:
            self.logger.error(f"ファイル '{file_name}' のメタデータ取得に失敗しました: {str(e)}")
        
        return {}
    
    def get_complete_metadata(self, file_path: str, source_dir: str) -> Dict[str, Any]:
        """
        完全なメタデータを取得します（階層的メタデータ + ファイル固有メタデータ）。
        
        Args:
            file_path: 対象ファイルのパス
            source_dir: ソースディレクトリのパス
            
        Returns:
            完全なメタデータ辞書
        """
        # 階層的メタデータを収集
        hierarchical_metadata = self.collect_hierarchical_metadata(file_path, source_dir)
        
        # ファイル固有メタデータを取得
        file_specific_metadata = self.get_file_specific_metadata(file_path, source_dir)
        
        # ファイル固有メタデータが優先される形でマージ
        complete_metadata = self._deep_merge(hierarchical_metadata, file_specific_metadata)
        
        self.logger.debug(f"ファイル '{file_path}' の完全メタデータを作成しました")
        return complete_metadata
    
    def _deep_merge(self, base_dict: Dict[str, Any], update_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        辞書の深いマージを行います。
        
        Args:
            base_dict: ベースとなる辞書
            update_dict: 更新する辞書
            
        Returns:
            マージされた辞書
        """
        result = base_dict.copy()
        
        for key, value in update_dict.items():
            if (
                key in result 
                and isinstance(result[key], dict) 
                and isinstance(value, dict)
            ):
                # 両方が辞書の場合は再帰的にマージ
                result[key] = self._deep_merge(result[key], value)
            else:
                # そうでなければ上書き
                result[key] = value
        
        return result
    
    def validate_metadata_structure(self, metadata_path: str) -> List[str]:
        """
        メタデータファイルの構造を検証します。
        
        Args:
            metadata_path: メタデータファイルのパス
            
        Returns:
            検証エラーメッセージのリスト（空の場合は正常）
        """
        errors = []
        
        try:
            data = self.load_metadata_file(metadata_path)
            
            # 基本構造の検証
            if not isinstance(data, dict):
                errors.append("メタデータファイルのルートは辞書である必要があります")
                return errors
            
            # metadataセクションの検証
            if "metadata" in data:
                if not isinstance(data["metadata"], dict):
                    errors.append("'metadata'セクションは辞書である必要があります")
            
            # filesセクションの検証
            if "files" in data:
                if not isinstance(data["files"], dict):
                    errors.append("'files'セクションは辞書である必要があります")
                else:
                    for file_name, file_metadata in data["files"].items():
                        if not isinstance(file_metadata, dict):
                            errors.append(f"ファイル '{file_name}' のメタデータは辞書である必要があります")
            
            # 許可されていないトップレベルキーの検証
            allowed_keys = {"metadata", "files"}
            for key in data.keys():
                if key not in allowed_keys:
                    errors.append(f"許可されていないトップレベルキー '{key}' があります（許可: {', '.join(allowed_keys)}）")
            
        except Exception as e:
            errors.append(f"メタデータファイルの読み込みエラー: {str(e)}")
        
        return errors
    
    def find_metadata_files(self, directory: str) -> List[str]:
        """
        指定されたディレクトリ以下の全ての.metadata.yamlファイルを検索します。
        
        Args:
            directory: 検索するディレクトリのパス
            
        Returns:
            見つかった.metadata.yamlファイルのパスのリスト
        """
        metadata_files = []
        directory_path = Path(directory)
        
        if not directory_path.exists() or not directory_path.is_dir():
            self.logger.warning(f"ディレクトリ '{directory}' が存在しないか、ディレクトリではありません")
            return metadata_files
        
        # 再帰的に.metadata.yamlファイルを検索
        for metadata_path in directory_path.glob(f"**/{self.METADATA_FILE_NAME}"):
            metadata_files.append(str(metadata_path))
        
        self.logger.info(f"ディレクトリ '{directory}' で {len(metadata_files)} 個のメタデータファイルを発見しました")
        return metadata_files
    
    def get_available_metadata_fields(self, directory: str) -> Dict[str, Any]:
        """
        指定されたディレクトリ以下の全てのメタデータファイルから
        利用可能なフィールド情報を収集します。
        
        Args:
            directory: 検索するディレクトリのパス
            
        Returns:
            フィールド名をキー、出現回数と値の例を値とする辞書
        """
        field_stats = {}
        metadata_files = self.find_metadata_files(directory)
        
        for metadata_file in metadata_files:
            try:
                data = self.load_metadata_file(metadata_file)
                
                # metadataセクションのフィールドを収集
                if "metadata" in data:
                    self._collect_field_stats(data["metadata"], field_stats)
                
                # filesセクション内の各ファイルのメタデータフィールドを収集
                if "files" in data:
                    for file_name, file_metadata in data["files"].items():
                        self._collect_field_stats(file_metadata, field_stats)
                        
            except Exception as e:
                self.logger.error(f"メタデータファイル '{metadata_file}' の解析に失敗しました: {str(e)}")
                continue
        
        self.logger.info(f"利用可能なメタデータフィールド: {len(field_stats)} 個")
        return field_stats
    
    def _collect_field_stats(self, metadata: Dict[str, Any], field_stats: Dict[str, Any]) -> None:
        """
        メタデータから統計情報を収集します（内部メソッド）。
        
        Args:
            metadata: メタデータ辞書
            field_stats: 統計情報を格納する辞書
        """
        for field_name, field_value in metadata.items():
            if field_name not in field_stats:
                field_stats[field_name] = {
                    "count": 0,
                    "type": type(field_value).__name__,
                    "examples": set()
                }
            
            field_stats[field_name]["count"] += 1
            
            # 値の例を収集（文字列化して保存、最大5個まで）
            if len(field_stats[field_name]["examples"]) < 5:
                if isinstance(field_value, (str, int, float, bool)):
                    field_stats[field_name]["examples"].add(str(field_value))
                elif isinstance(field_value, (list, dict)):
                    field_stats[field_name]["examples"].add(str(type(field_value).__name__))
        
        # setをlistに変換（JSON化可能にするため）
        for field_name in field_stats:
            if isinstance(field_stats[field_name]["examples"], set):
                field_stats[field_name]["examples"] = list(field_stats[field_name]["examples"])