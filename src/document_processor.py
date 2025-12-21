"""
ドキュメント処理モジュール

マークダウン、テキスト、パワーポイント、PDFなどのファイルの読み込みと解析、チャンク分割を行います。
"""

import logging
import os
import json
from pathlib import Path
from typing import List, Dict, Any
import hashlib
import time

import markitdown
from .metadata_processor import MetadataProcessor


class DocumentProcessor:
    """
    ドキュメント処理クラス

    マークダウン、テキスト、パワーポイント、PDFなどのファイルの読み込みと解析、チャンク分割を行います。

    Attributes:
        logger: ロガー
    """

    # サポートするファイル拡張子
    SUPPORTED_EXTENSIONS = {
        "text": [".txt", ".md", ".markdown"],
        "office": [".ppt", ".pptx", ".doc", ".docx"],
        "pdf": [".pdf"],
    }

    def __init__(self):
        """
        DocumentProcessorのコンストラクタ
        """
        # ロガーの設定
        self.logger = logging.getLogger("document_processor")
        self.logger.setLevel(logging.INFO)
        
        # メタデータプロセッサーの初期化
        self.metadata_processor = MetadataProcessor()

    def read_file(self, file_path: str) -> str:
        """
        ファイルを読み込みます。

        Args:
            file_path: ファイルのパス

        Returns:
            ファイルの内容

        Raises:
            FileNotFoundError: ファイルが見つからない場合
            IOError: ファイルの読み込みに失敗した場合
        """
        try:
            # ファイル拡張子を取得
            ext = Path(file_path).suffix.lower()

            # テキストファイル（マークダウン含む）の場合
            if ext in self.SUPPORTED_EXTENSIONS["text"]:
                absolute_path = os.path.abspath(os.path.expanduser(file_path))
                with open(absolute_path, "r", encoding="utf-8") as f:
                    content = f.read()
                    # NUL文字を削除
                    content = content.replace("\x00", "")
                self.logger.info(f"テキストファイル '{file_path}' を読み込みました")
                return content

            # パワーポイント、Word、PDFの場合はmarkitdownを使用して変換
            elif ext in self.SUPPORTED_EXTENSIONS["office"] or ext in self.SUPPORTED_EXTENSIONS["pdf"]:
                return self.convert_to_markdown(file_path)

            # サポートしていない拡張子の場合
            else:
                self.logger.warning(f"サポートしていないファイル形式です: {file_path}")
                return ""

        except FileNotFoundError:
            self.logger.error(f"ファイル '{file_path}' が見つかりません")
            raise
        except IOError as e:
            self.logger.error(f"ファイル '{file_path}' の読み込みに失敗しました: {str(e)}")
            raise

    def convert_to_markdown(self, file_path: str) -> str:
        """
        パワーポイント、Word、PDFなどのファイルをマークダウンに変換します。

        Args:
            file_path: ファイルのパス

        Returns:
            マークダウンに変換された内容

        Raises:
            Exception: 変換に失敗した場合
        """
        try:
            # ファイルURIを作成 - 相対パスを正しく解決してURLエンコード
            absolute_path = os.path.abspath(os.path.expanduser(file_path))
            from urllib.parse import quote
            # パス区切り文字（/）以外をURLエンコード
            encoded_path = quote(absolute_path, safe='/')
            file_uri = f"file://{encoded_path}"

            # markitdownを使用して変換
            markdown_content = markitdown.MarkItDown().convert_uri(file_uri).markdown
            # NUL文字を削除
            markdown_content = markdown_content.replace("\x00", "")

            self.logger.info(f"ファイル '{file_path}' をマークダウンに変換しました")
            return markdown_content
        except Exception as e:
            self.logger.error(f"ファイル '{file_path}' のマークダウン変換に失敗しました: {str(e)}")
            raise

    def split_into_chunks(self, text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
        """
        テキストをチャンクに分割します。

        Args:
            text: 分割するテキスト
            chunk_size: チャンクサイズ（文字数）
            overlap: チャンク間のオーバーラップ（文字数）

        Returns:
            チャンクのリスト
        """
        if not text:
            return []

        chunks = []
        start = 0
        text_length = len(text)

        while start < text_length:
            end = min(start + chunk_size, text_length)

            # 文の途中で切らないように調整
            if end < text_length:
                # 次の改行または句点を探す
                next_newline = text.find("\n", end)
                next_period = text.find("。", end)

                if next_newline != -1 and (next_period == -1 or next_newline < next_period):
                    end = next_newline + 1  # 改行を含める
                elif next_period != -1:
                    end = next_period + 1  # 句点を含める

            chunks.append(text[start:end])
            start = end - overlap if end - overlap > start else end

            # 終了条件
            if start >= text_length:
                break

        self.logger.info(f"テキストを {len(chunks)} チャンクに分割しました")
        return chunks

    def calculate_file_hash(self, file_path: str) -> str:
        """
        ファイルのハッシュ値を計算します。

        Args:
            file_path: ファイルのパス

        Returns:
            ファイルのSHA-256ハッシュ値
        """
        try:
            with open(file_path, "rb") as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()
            return file_hash
        except Exception as e:
            self.logger.error(f"ファイル '{file_path}' のハッシュ計算に失敗しました: {str(e)}")
            # エラーが発生した場合は、タイムスタンプをハッシュとして使用
            return f"timestamp-{int(time.time())}"

    def get_file_metadata(self, file_path: str) -> Dict[str, Any]:
        """
        ファイルのメタデータを取得します。

        Args:
            file_path: ファイルのパス

        Returns:
            ファイルのメタデータ（ハッシュ値、最終更新日時など）
        """
        try:
            file_stat = os.stat(file_path)
            return {
                "hash": self.calculate_file_hash(file_path),
                "mtime": file_stat.st_mtime,
                "size": file_stat.st_size,
                "path": file_path,
            }
        except Exception as e:
            self.logger.error(f"ファイル '{file_path}' のメタデータ取得に失敗しました: {str(e)}")
            # エラーが発生した場合は、デフォルト値を返す
            return {
                "hash": f"error-{int(time.time())}",
                "mtime": 0,
                "size": 0,
                "path": file_path,
            }

    def load_file_registry(self, processed_dir: str) -> Dict[str, Dict[str, Any]]:
        """
        処理済みファイルのレジストリを読み込みます。

        Args:
            processed_dir: 処理済みファイルを保存するディレクトリのパス

        Returns:
            処理済みファイルのレジストリ（ファイルパスをキーとするメタデータの辞書）
        """
        registry_path = Path(processed_dir) / "file_registry.json"
        if not registry_path.exists():
            return {}

        try:
            with open(registry_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            self.logger.error(f"ファイルレジストリの読み込みに失敗しました: {str(e)}")
            return {}

    def save_file_registry(self, processed_dir: str, registry: Dict[str, Dict[str, Any]]) -> None:
        """
        処理済みファイルのレジストリを保存します。

        Args:
            processed_dir: 処理済みファイルを保存するディレクトリのパス
            registry: 処理済みファイルのレジストリ
        """
        registry_path = Path(processed_dir) / "file_registry.json"
        try:
            # 処理済みディレクトリが存在しない場合は作成
            os.makedirs(Path(processed_dir), exist_ok=True)

            with open(registry_path, "w", encoding="utf-8") as f:
                json.dump(registry, f, ensure_ascii=False, indent=2)
            self.logger.info(f"ファイルレジストリを保存しました: {registry_path}")
        except Exception as e:
            self.logger.error(f"ファイルレジストリの保存に失敗しました: {str(e)}")

    def process_file(
        self, file_path: str, processed_dir: str, chunk_size: int = 500, overlap: int = 100, source_dir: str = None
    ) -> List[Dict[str, Any]]:
        """
        ファイルを処理します。

        Args:
            file_path: ファイルのパス
            processed_dir: 処理済みファイルを保存するディレクトリのパス
            chunk_size: チャンクサイズ（文字数）
            overlap: チャンク間のオーバーラップ（文字数）
            source_dir: ソースディレクトリのパス（メタデータ処理に必要）

        Returns:
            処理結果のリスト（各要素はチャンク情報を含む辞書）
        """
        try:
            # ファイルを読み込む
            content = self.read_file(file_path)
            if not content:
                return []

            # ファイルパスからディレクトリ構造を取得
            file_path_obj = Path(file_path)
            relative_path = file_path_obj.relative_to(Path(file_path_obj.parts[0]) / Path(file_path_obj.parts[1]))
            parent_dirs = relative_path.parent.parts

            # ディレクトリ名をサフィックスとして使用
            dir_suffix = "_".join(parent_dirs) if parent_dirs else ""

            # 処理済みファイル名を生成
            processed_file_name = f"{file_path_obj.stem}{('_' + dir_suffix) if dir_suffix else ''}.md"
            processed_file_path = Path(processed_dir) / processed_file_name

            # 処理済みディレクトリが存在しない場合は作成
            os.makedirs(Path(processed_dir), exist_ok=True)

            # 処理済みファイルに書き込む
            with open(processed_file_path, "w", encoding="utf-8") as f:
                f.write(content)

            self.logger.info(f"処理済みファイルを保存しました: {processed_file_path}")

            # メタデータを取得（source_dirが指定されている場合のみ）
            custom_metadata = {}
            if source_dir:
                try:
                    custom_metadata = self.metadata_processor.get_complete_metadata(file_path, source_dir)
                    if custom_metadata:
                        self.logger.debug(f"ファイル '{file_path}' のカスタムメタデータを取得しました")
                except Exception as e:
                    self.logger.warning(f"ファイル '{file_path}' のメタデータ取得に失敗しました: {str(e)}")
                    custom_metadata = {}

            # チャンクに分割
            chunks = self.split_into_chunks(content, chunk_size, overlap)

            # 結果を作成
            results = []
            for i, chunk in enumerate(chunks):
                document_id = f"{processed_file_name}_{i}"
                
                # 基本メタデータを作成
                base_metadata = {
                    "file_name": file_path_obj.name,
                    "directory": str(file_path_obj.parent),
                    "directory_suffix": dir_suffix,
                }
                
                # カスタムメタデータをマージ（カスタムメタデータが優先）
                merged_metadata = self.metadata_processor._deep_merge(base_metadata, custom_metadata)
                
                results.append(
                    {
                        "document_id": document_id,
                        "content": chunk,
                        "file_path": str(processed_file_path),
                        "original_file_path": file_path,
                        "chunk_index": i,
                        "metadata": merged_metadata,
                    }
                )

            self.logger.info(f"ファイル '{file_path}' を処理しました（{len(results)} チャンク）")
            return results

        except Exception as e:
            self.logger.error(f"ファイル '{file_path}' の処理中にエラーが発生しました: {str(e)}")
            raise

    def process_directory(
        self, source_dir: str, processed_dir: str, chunk_size: int = 500, overlap: int = 100, incremental: bool = False
    ) -> List[Dict[str, Any]]:
        """
        ディレクトリ内のファイルを処理します。

        Args:
            source_dir: 原稿ファイルが含まれるディレクトリのパス
            processed_dir: 処理済みファイルを保存するディレクトリのパス
            chunk_size: チャンクサイズ（文字数）
            overlap: チャンク間のオーバーラップ（文字数）
            incremental: 差分のみを処理するかどうか

        Returns:
            処理結果のリスト（各要素はチャンク情報を含む辞書）
        """
        results = []
        source_directory = Path(source_dir)

        if not source_directory.exists() or not source_directory.is_dir():
            self.logger.error(f"ディレクトリ '{source_dir}' が見つからないか、ディレクトリではありません")
            raise FileNotFoundError(f"ディレクトリ '{source_dir}' が見つからないか、ディレクトリではありません")

        # サポートするファイル拡張子を全て取得
        all_extensions = []
        for ext_list in self.SUPPORTED_EXTENSIONS.values():
            all_extensions.extend(ext_list)

        # ファイルを検索
        files = []
        for ext in all_extensions:
            files.extend(list(source_directory.glob(f"**/*{ext}")))

        self.logger.info(f"ディレクトリ '{source_dir}' 内に {len(files)} 個のファイルが見つかりました")

        # 差分処理の場合、ファイルレジストリを読み込む
        if incremental:
            file_registry = self.load_file_registry(processed_dir)
            self.logger.info(f"ファイルレジストリから {len(file_registry)} 個のファイル情報を読み込みました")
        else:
            file_registry = {}

        # 処理対象のファイルを特定
        files_to_process = []
        for file_path in files:
            str_path = str(file_path)
            if incremental:
                # ファイルのメタデータを取得
                current_metadata = self.get_file_metadata(str_path)

                # レジストリに存在しない、またはハッシュ値が変更されている場合のみ処理
                if (
                    str_path not in file_registry
                    or file_registry[str_path].get("hash") != current_metadata.get("hash")
                    or file_registry[str_path].get("mtime") != current_metadata.get("mtime")
                    or file_registry[str_path].get("size") != current_metadata.get("size")
                ):
                    files_to_process.append(file_path)
                    # レジストリを更新
                    file_registry[str_path] = current_metadata
            else:
                # 差分処理でない場合は全てのファイルを処理
                files_to_process.append(file_path)
                # レジストリを更新
                file_registry[str_path] = self.get_file_metadata(str_path)

        self.logger.info(f"処理対象のファイル数: {len(files_to_process)} / {len(files)}")

        # 各ファイルを処理
        for file_path in files_to_process:
            try:
                file_results = self.process_file(str(file_path), processed_dir, chunk_size, overlap, source_dir)
                results.extend(file_results)
            except Exception as e:
                self.logger.error(f"ファイル '{file_path}' の処理中にエラーが発生しました: {str(e)}")
                # エラーが発生しても処理を続行
                continue

        # ファイルレジストリを保存
        self.save_file_registry(processed_dir, file_registry)

        self.logger.info(f"ディレクトリ '{source_dir}' 内のファイルを処理しました（合計 {len(results)} チャンク）")
        return results
    
    def get_available_metadata_fields(self, source_dir: str) -> Dict[str, Any]:
        """
        利用可能なメタデータフィールド情報を取得します。
        
        Args:
            source_dir: ソースディレクトリのパス
            
        Returns:
            利用可能なメタデータフィールドの統計情報
        """
        return self.metadata_processor.get_available_metadata_fields(source_dir)
    
    def validate_metadata_files(self, source_dir: str) -> Dict[str, List[str]]:
        """
        ソースディレクトリ内の全てのメタデータファイルを検証します。
        
        Args:
            source_dir: ソースディレクトリのパス
            
        Returns:
            ファイルパスをキー、エラーメッセージリストを値とする辞書
        """
        validation_results = {}
        metadata_files = self.metadata_processor.find_metadata_files(source_dir)
        
        for metadata_file in metadata_files:
            errors = self.metadata_processor.validate_metadata_structure(metadata_file)
            if errors:
                validation_results[metadata_file] = errors
            
        return validation_results

    def get_files_in_directory(self, source_dir: str) -> List[str]:
        """
        ディレクトリ内の対象ファイルのリストを取得します。

        Args:
            source_dir: ソースディレクトリのパス

        Returns:
            ファイルパスのリスト
        """
        if not os.path.exists(source_dir):
            return []

        files = []
        supported_extensions = set()
        
        # サポートする拡張子を収集
        for ext_list in self.SUPPORTED_EXTENSIONS.values():
            supported_extensions.update(ext_list)

        # ディレクトリを再帰的に検索
        for root, dirs, file_names in os.walk(source_dir):
            for file_name in file_names:
                file_path = os.path.join(root, file_name)
                extension = Path(file_path).suffix.lower()
                
                # サポートされている拡張子のファイルのみを含める
                if extension in supported_extensions:
                    files.append(file_path)

        return files

    def get_file_metadata(self, file_path: str, source_dir: str = None) -> Dict[str, Any]:
        """
        指定されたファイルのメタデータを取得します。

        Args:
            file_path: ファイルパス
            source_dir: ソースディレクトリパス（指定しない場合はファイルのディレクトリを使用）

        Returns:
            ファイルのメタデータ辞書
        """
        try:
            # ファイルが存在しない場合は空の辞書を返す
            if not os.path.exists(file_path):
                return {}

            # source_dirが指定されない場合はファイルのディレクトリを使用
            if source_dir is None:
                source_dir = os.path.dirname(file_path)
            
            # メタデータプロセッサを使用してファイルのメタデータを取得
            metadata = self.metadata_processor.get_complete_metadata(file_path, source_dir)
            
            return metadata

        except Exception as e:
            self.logger.error(f"ファイル '{file_path}' のメタデータ取得中にエラーが発生しました: {str(e)}")
            return {}
