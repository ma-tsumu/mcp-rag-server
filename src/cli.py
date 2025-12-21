#!/usr/bin/env python
"""
MCP RAG Server CLI

インデックスのクリアとインデックス化を行うためのコマンドラインインターフェース
"""

import sys
import os
import argparse
import logging
import json
from pathlib import Path
from dotenv import load_dotenv

from .rag_tools import create_rag_service_from_env


def setup_logging():
    """
    ロギングの設定
    """
    # ログディレクトリの作成
    os.makedirs("logs", exist_ok=True)

    # ロギングの設定
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(os.path.join("logs", "mcp_rag_cli.log"), encoding="utf-8"),
        ],
    )
    return logging.getLogger("cli")


def clear_index():
    """
    インデックスをクリアする
    """
    logger = setup_logging()
    logger.info("インデックスをクリアしています...")

    # 環境変数の読み込み
    load_dotenv()

    # RAGサービスの作成
    rag_service = create_rag_service_from_env()

    # 処理済みディレクトリのパス
    processed_dir = os.environ.get("PROCESSED_DIR", "data/processed")

    # ファイルレジストリの削除
    registry_path = Path(processed_dir) / "file_registry.json"
    if registry_path.exists():
        try:
            registry_path.unlink()
            logger.info(f"ファイルレジストリを削除しました: {registry_path}")
            print(f"ファイルレジストリを削除しました: {registry_path}")
        except Exception as e:
            logger.error(f"ファイルレジストリの削除に失敗しました: {str(e)}")
            print(f"ファイルレジストリの削除に失敗しました: {str(e)}")

    # インデックスをクリア
    result = rag_service.clear_index()

    if result["success"]:
        logger.info(f"インデックスをクリアしました（{result['deleted_count']} ドキュメントを削除）")
        print(f"インデックスをクリアしました（{result['deleted_count']} ドキュメントを削除）")
    else:
        logger.error(f"インデックスのクリアに失敗しました: {result.get('error', '不明なエラー')}")
        print(f"インデックスのクリアに失敗しました: {result.get('error', '不明なエラー')}")
        sys.exit(1)


def index_documents(directory_path, chunk_size=500, chunk_overlap=100, incremental=False):
    """
    ドキュメントをインデックス化する

    Args:
        directory_path: インデックス化するドキュメントが含まれるディレクトリのパス
        chunk_size: チャンクサイズ（文字数）
        chunk_overlap: チャンク間のオーバーラップ（文字数）
        incremental: 差分のみをインデックス化するかどうか
    """
    logger = setup_logging()
    if incremental:
        logger.info(f"ディレクトリ '{directory_path}' 内の差分ファイルをインデックス化しています...")
    else:
        logger.info(f"ディレクトリ '{directory_path}' 内のドキュメントをインデックス化しています...")

    # 環境変数の読み込み
    load_dotenv()

    # ディレクトリの存在確認
    if not os.path.exists(directory_path):
        logger.error(f"ディレクトリ '{directory_path}' が見つかりません")
        print(f"エラー: ディレクトリ '{directory_path}' が見つかりません")
        sys.exit(1)

    if not os.path.isdir(directory_path):
        logger.error(f"'{directory_path}' はディレクトリではありません")
        print(f"エラー: '{directory_path}' はディレクトリではありません")
        sys.exit(1)

    # RAGサービスの作成
    rag_service = create_rag_service_from_env()

    # 処理済みディレクトリのパス
    processed_dir = os.environ.get("PROCESSED_DIR", "data/processed")

    # インデックス化を実行
    if incremental:
        print(f"ディレクトリ '{directory_path}' 内の差分ファイルをインデックス化しています...")
    else:
        print(f"ディレクトリ '{directory_path}' 内のドキュメントをインデックス化しています...")

    # 進捗状況を表示するためのカウンタ
    processed_files = 0

    # 処理前にファイル数を取得
    total_files = 0
    for root, _, files in os.walk(directory_path):
        for file in files:
            file_path = os.path.join(root, file)
            ext = os.path.splitext(file_path)[1].lower()
            if ext in [".md", ".markdown", ".txt", ".pdf", ".ppt", ".pptx", ".doc", ".docx"]:
                total_files += 1

    print(f"合計 {total_files} 個のファイルを検索しました...")

    # 元のRAGServiceのindex_documentsメソッドを呼び出す前に、
    # DocumentProcessorのprocess_directoryメソッドをオーバーライドして進捗を表示
    original_process_directory = rag_service.document_processor.process_directory

    def process_directory_with_progress(source_dir, processed_dir, chunk_size=500, overlap=100, incremental=False):
        nonlocal processed_files
        results = []
        source_directory = Path(source_dir)

        if not source_directory.exists() or not source_directory.is_dir():
            logger.error(f"ディレクトリ '{source_dir}' が見つからないか、ディレクトリではありません")
            raise FileNotFoundError(f"ディレクトリ '{source_dir}' が見つからないか、ディレクトリではありません")

        # サポートするファイル拡張子を全て取得
        all_extensions = []
        for ext_list in rag_service.document_processor.SUPPORTED_EXTENSIONS.values():
            all_extensions.extend(ext_list)

        # ファイルを検索
        files = []
        for ext in all_extensions:
            files.extend(list(source_directory.glob(f"**/*{ext}")))

        logger.info(f"ディレクトリ '{source_dir}' 内に {len(files)} 個のファイルが見つかりました")

        # 差分処理の場合、ファイルレジストリを読み込む
        if incremental:
            file_registry = rag_service.document_processor.load_file_registry(processed_dir)
            logger.info(f"ファイルレジストリから {len(file_registry)} 個のファイル情報を読み込みました")

            # 処理対象のファイルを特定
            files_to_process = []
            for file_path in files:
                str_path = str(file_path)
                # ファイルのメタデータを取得
                current_metadata = rag_service.document_processor.get_file_metadata(str_path)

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

            print(f"処理対象のファイル数: {len(files_to_process)} / {len(files)}")

            # 各ファイルを処理
            for i, file_path in enumerate(files_to_process):
                try:
                    file_results = rag_service.document_processor.process_file(
                        str(file_path), processed_dir, chunk_size, overlap
                    )
                    results.extend(file_results)
                    processed_files += 1
                    print(
                        f"処理中... {processed_files}/{len(files_to_process)} ファイル ({(processed_files / len(files_to_process) * 100):.1f}%): {file_path}"
                    )
                except Exception as e:
                    logger.error(f"ファイル '{file_path}' の処理中にエラーが発生しました: {str(e)}")
                    # エラーが発生しても処理を続行
                    continue

            # ファイルレジストリを保存
            rag_service.document_processor.save_file_registry(processed_dir, file_registry)
        else:
            # 差分処理でない場合は全てのファイルを処理
            for i, file_path in enumerate(files):
                try:
                    file_results = rag_service.document_processor.process_file(
                        str(file_path), processed_dir, chunk_size, overlap
                    )
                    results.extend(file_results)
                    processed_files += 1
                    print(
                        f"処理中... {processed_files}/{total_files} ファイル ({(processed_files / total_files * 100):.1f}%): {file_path}"
                    )
                except Exception as e:
                    logger.error(f"ファイル '{file_path}' の処理中にエラーが発生しました: {str(e)}")
                    # エラーが発生しても処理を続行
                    continue

            # 全ファイル処理の場合も、新しいレジストリを作成して保存
            file_registry = {}
            for file_path in files:
                str_path = str(file_path)
                file_registry[str_path] = rag_service.document_processor.get_file_metadata(str_path)
            rag_service.document_processor.save_file_registry(processed_dir, file_registry)

        logger.info(f"ディレクトリ '{source_dir}' 内のファイルを処理しました（合計 {len(results)} チャンク）")
        return results

    # 進捗表示付きの処理メソッドに置き換え
    rag_service.document_processor.process_directory = process_directory_with_progress

    # インデックス化を実行
    result = rag_service.index_documents(directory_path, processed_dir, chunk_size, chunk_overlap, incremental)

    # 元のメソッドに戻す
    rag_service.document_processor.process_directory = original_process_directory

    if result["success"]:
        incremental_text = "差分" if incremental else "全て"
        logger.info(
            f"インデックス化が完了しました（{incremental_text}のファイルを処理、{result['document_count']} ドキュメント、{result['processing_time']:.2f} 秒）"
        )
        print(
            f"インデックス化が完了しました（{incremental_text}のファイルを処理）\n"
            f"- ドキュメント数: {result['document_count']}\n"
            f"- 処理時間: {result['processing_time']:.2f} 秒\n"
            f"- メッセージ: {result.get('message', '')}"
        )
    else:
        logger.error(f"インデックス化に失敗しました: {result.get('error', '不明なエラー')}")
        print(
            f"インデックス化に失敗しました\n"
            f"- エラー: {result.get('error', '不明なエラー')}\n"
            f"- 処理時間: {result['processing_time']:.2f} 秒"
        )
        sys.exit(1)


def get_document_count():
    """
    インデックス内のドキュメント数を取得する
    """
    logger = setup_logging()
    logger.info("インデックス内のドキュメント数を取得しています...")

    # 環境変数の読み込み
    load_dotenv()

    # RAGサービスの作成
    rag_service = create_rag_service_from_env()

    # ドキュメント数を取得
    try:
        count = rag_service.get_document_count()
        logger.info(f"インデックス内のドキュメント数: {count}")
        print(f"インデックス内のドキュメント数: {count}")
    except Exception as e:
        logger.error(f"ドキュメント数の取得中にエラーが発生しました: {str(e)}")
        print(f"ドキュメント数の取得中にエラーが発生しました: {str(e)}")
        sys.exit(1)


def search_documents(query, filters=None, limit=5, source_dir=None, show_metadata=False):
    """
    ドキュメント検索を実行する
    
    Args:
        query: 検索クエリ
        filters: フィルタ辞書
        limit: 返す結果の数
        source_dir: ソースディレクトリのパス
        show_metadata: メタデータを表示するかどうか
    """
    logger = setup_logging()
    logger.info(f"クエリ '{query}' で検索を実行しています...")
    
    # 環境変数の読み込み
    load_dotenv()
    
    # RAGサービスの作成
    rag_service = create_rag_service_from_env()
    
    try:
        # ドキュメント数を確認
        doc_count = rag_service.get_document_count()
        if doc_count == 0:
            print("エラー: インデックスにドキュメントが存在しません")
            print("CLIコマンド `uv run python -m src.cli index` を使用してドキュメントをインデックス化してください")
            sys.exit(1)
        
        # 検索を実行
        results = rag_service.search(query, limit=limit, filters=filters)
        
        if not results:
            print(f"クエリ '{query}' に一致する結果が見つかりませんでした")
            return
        
        # 結果を表示
        filter_info = f" (フィルタ: {json.dumps(filters, ensure_ascii=False)})" if filters else ""
        print(f"検索結果: '{query}'{filter_info} ({len(results)} 件)")
        print("=" * 80)
        
        for i, result in enumerate(results[:limit], 1):
            file_name = os.path.basename(result['file_path'])
            similarity = result.get('similarity', 0) * 100
            
            print(f"\n[{i}] {file_name} (類似度: {similarity:.2f}%)")
            print(f"チャンク: {result['chunk_index']}")
            
            if show_metadata and result.get('metadata'):
                print(f"メタデータ: {json.dumps(result['metadata'], ensure_ascii=False, indent=2)}")
            
            print(f"内容:\n{result['content']}")
            print("-" * 40)
        
        logger.info(f"検索が完了しました: {len(results)} 件の結果")
        
    except Exception as e:
        logger.error(f"検索中にエラーが発生しました: {str(e)}")
        print(f"検索中にエラーが発生しました: {str(e)}")
        sys.exit(1)


def validate_metadata(source_dir):
    """
    メタデータファイルを検証する
    
    Args:
        source_dir: ソースディレクトリのパス
    """
    logger = setup_logging()
    logger.info(f"ディレクトリ '{source_dir}' のメタデータファイルを検証しています...")
    
    # 環境変数の読み込み
    load_dotenv()
    
    # ディレクトリの存在確認
    if not os.path.exists(source_dir):
        logger.error(f"ディレクトリ '{source_dir}' が見つかりません")
        print(f"エラー: ディレクトリ '{source_dir}' が見つかりません")
        sys.exit(1)
    
    # RAGサービスの作成
    rag_service = create_rag_service_from_env()
    
    try:
        # メタデータファイルを検証
        validation_results = rag_service.validate_metadata_files(source_dir)
        
        if not validation_results:
            print(f"✅ ディレクトリ '{source_dir}' 内の全てのメタデータファイルは正常です")
            logger.info("メタデータファイルの検証が成功しました")
            return
        
        # エラーがある場合は表示
        print(f"❌ ディレクトリ '{source_dir}' 内で {len(validation_results)} 個のメタデータファイルにエラーが見つかりました:")
        print("=" * 80)
        
        for file_path, errors in validation_results.items():
            relative_path = os.path.relpath(file_path, source_dir)
            print(f"\n📄 ファイル: {relative_path}")
            for error in errors:
                print(f"  - {error}")
        
        print("\n" + "=" * 80)
        print("メタデータファイルを修正してから再度検証してください")
        logger.error(f"メタデータファイルの検証で {len(validation_results)} 個のエラーが見つかりました")
        sys.exit(1)
        
    except Exception as e:
        logger.error(f"メタデータ検証中にエラーが発生しました: {str(e)}")
        print(f"メタデータ検証中にエラーが発生しました: {str(e)}")
        sys.exit(1)


def show_metadata_fields(source_dir=None, from_database=True):
    """
    利用可能なメタデータフィールド情報を表示する
    
    Args:
        source_dir: ソースディレクトリのパス
        from_database: データベースから取得するかどうか
    """
    logger = setup_logging()
    
    if from_database:
        logger.info("データベースからメタデータフィールド情報を取得しています...")
    else:
        logger.info(f"ディレクトリ '{source_dir}' からメタデータフィールド情報を取得しています...")
    
    # 環境変数の読み込み
    load_dotenv()
    
    # RAGサービスの作成
    rag_service = create_rag_service_from_env()
    
    try:
        # メタデータフィールド情報を取得
        if from_database:
            fields_info = rag_service.get_available_metadata_fields()
            source_info = "データベース"
        else:
            if not source_dir:
                print("エラー: ファイルシステムから取得する場合は --source-dir パラメータが必要です")
                sys.exit(1)
            fields_info = rag_service.get_available_metadata_fields(source_dir=source_dir, from_database=False)
            source_info = f"ディレクトリ '{source_dir}'"
        
        # サポートされているフィルタ演算子も取得
        operators = rag_service.get_supported_filter_operators()
        
        if not fields_info:
            print(f"{source_info} にメタデータフィールドが見つかりませんでした")
            return
        
        # 結果を表示
        print(f"利用可能なメタデータフィールド ({source_info}):")
        print("=" * 80)
        
        for field_name, stats in fields_info.items():
            examples = ", ".join(stats.get("examples", [])[:3])  # 最大3個の例を表示
            if len(stats.get("examples", [])) > 3:
                examples += "..."
            
            print(f"📋 {field_name}:")
            print(f"   型: {stats.get('type', 'unknown')}")
            print(f"   出現回数: {stats.get('count', 0)}")
            print(f"   例: {examples}")
            print()
        
        # サポートされているフィルタ演算子を表示
        print("サポートされているフィルタ演算子:")
        print("=" * 80)
        for op_name, description in operators.items():
            print(f"🔧 {op_name}: {description}")
        
        print("\nフィルタの使用例:")
        print("-" * 40)
        example_filter = {
            "organization": "3GPP",
            "document_type": {"in": ["specification", "report"]},
            "title": {"contains": "MIMO"}
        }
        print(json.dumps(example_filter, ensure_ascii=False, indent=2))
        
        logger.info(f"メタデータフィールド情報を取得しました: {len(fields_info)} 個のフィールド")
        
    except Exception as e:
        logger.error(f"メタデータフィールド情報の取得中にエラーが発生しました: {str(e)}")
        print(f"メタデータフィールド情報の取得中にエラーが発生しました: {str(e)}")
        sys.exit(1)


def parse_filters(args):
    """
    コマンドライン引数からフィルタを解析する
    
    Args:
        args: argparse.Namespaceオブジェクト
        
    Returns:
        dict: 解析されたフィルタ辞書（Noneの場合もあり）
    """
    filters = None
    
    if args.filter_json:
        try:
            filters = json.loads(args.filter_json)
        except json.JSONDecodeError as e:
            print(f"エラー: 不正なJSONフォーマットです: {str(e)}")
            sys.exit(1)
    elif args.filter:
        filters = {}
        for f in args.filter:
            if "=" not in f:
                print(f"エラー: フィルタは 'key=value' の形式で指定してください: {f}")
                sys.exit(1)
            key, value = f.split("=", 1)
            filters[key.strip()] = value.strip()
    
    return filters


def update_metadata(source_dir, dry_run=False):
    """
    既存ドキュメントのメタデータのみを更新する
    
    Args:
        source_dir: ソースディレクトリのパス
        dry_run: ドライランモード（更新対象の表示のみ）
    """
    logger = setup_logging()
    
    if dry_run:
        logger.info(f"ディレクトリ '{source_dir}' のメタデータ更新対象を確認しています（ドライラン）...")
    else:
        logger.info(f"ディレクトリ '{source_dir}' のメタデータを更新しています...")
    
    # 環境変数の読み込み
    load_dotenv()
    
    # ディレクトリの存在確認
    if not os.path.exists(source_dir):
        logger.error(f"ディレクトリ '{source_dir}' が見つかりません")
        print(f"エラー: ディレクトリ '{source_dir}' が見つかりません")
        sys.exit(1)
    
    # RAGサービスの作成
    rag_service = create_rag_service_from_env()
    
    try:
        # ドキュメント数を確認
        doc_count = rag_service.get_document_count()
        if doc_count == 0:
            print("エラー: インデックスにドキュメントが存在しません")
            print("CLIコマンド `uv run python -m src.cli index` を使用してドキュメントをインデックス化してください")
            sys.exit(1)
        
        # メタデータのみ更新を実行
        result = rag_service.update_metadata_only(source_dir, dry_run=dry_run)
        
        if not result["success"]:
            print(f"メタデータ更新中にエラーが発生しました: {result['error']}")
            logger.error(f"メタデータ更新エラー: {result['error']}")
            sys.exit(1)
        
        # 結果を表示
        if dry_run:
            print(f"📋 メタデータ更新対象: {result['file_count']} ファイル")
            print(f"処理時間: {result['processing_time']:.2f} 秒")
            print("=" * 80)
            
            if result.get('updates'):
                print("\n更新対象の詳細:")
                for i, update_info in enumerate(result['updates'][:10], 1):  # 最初の10件のみ表示
                    print(f"\n[{i}] {os.path.basename(update_info['file_path'])}")
                    print(f"    パス: {update_info['file_path']}")
                    if update_info['metadata']:
                        print("    メタデータ:")
                        for key, value in update_info['metadata'].items():
                            print(f"      {key}: {value}")
                    else:
                        print("    メタデータ: なし")
                
                if len(result['updates']) > 10:
                    print(f"\n... 他 {len(result['updates']) - 10} ファイル")
                    
            print("\n" + "=" * 80)
            print("💡 実際に更新するには --dry-run オプションを外して実行してください")
        else:
            print(f"✅ メタデータ更新が完了しました")
            print(f"- 対象ファイル数: {result['file_count']} ファイル")
            print(f"- 更新ドキュメント数: {result['updated_count']} ドキュメント")
            print(f"- 処理時間: {result['processing_time']:.2f} 秒")
            
        logger.info(result['message'])
        
    except Exception as e:
        logger.error(f"メタデータ更新中にエラーが発生しました: {str(e)}")
        print(f"メタデータ更新中にエラーが発生しました: {str(e)}")
        sys.exit(1)


def main():
    """
    メイン関数

    コマンドライン引数を解析し、適切な処理を実行します。
    """
    # コマンドライン引数の解析
    parser = argparse.ArgumentParser(
        description="MCP RAG Server CLI - インデックスのクリアとインデックス化を行うためのコマンドラインインターフェース"
    )
    subparsers = parser.add_subparsers(dest="command", help="実行するコマンド")

    # clearコマンド
    subparsers.add_parser("clear", help="インデックスをクリアする")

    # indexコマンド
    index_parser = subparsers.add_parser("index", help="ドキュメントをインデックス化する")
    index_parser.add_argument(
        "--directory",
        "-d",
        default=os.environ.get("SOURCE_DIR", "./data/source"),
        help="インデックス化するドキュメントが含まれるディレクトリのパス",
    )
    index_parser.add_argument("--chunk-size", "-s", type=int, default=500, help="チャンクサイズ（文字数）")
    index_parser.add_argument("--chunk-overlap", "-o", type=int, default=100, help="チャンク間のオーバーラップ（文字数）")
    index_parser.add_argument("--incremental", "-i", action="store_true", help="差分のみをインデックス化する")

    # countコマンド
    subparsers.add_parser("count", help="インデックス内のドキュメント数を取得する")

    # searchコマンド
    search_parser = subparsers.add_parser("search", help="ドキュメントを検索する")
    search_parser.add_argument("query", help="検索クエリ")
    search_parser.add_argument("--limit", "-l", type=int, default=5, help="返す結果の数（デフォルト: 5）")
    search_parser.add_argument("--filter", "-f", action="append", help="フィルタ（key=value形式、複数指定可能）")
    search_parser.add_argument("--filter-json", help="JSONフォーマットでフィルタを指定")
    search_parser.add_argument("--show-metadata", "-m", action="store_true", help="メタデータを表示する")

    # validate-metadataコマンド
    validate_parser = subparsers.add_parser("validate-metadata", help="メタデータファイルを検証する")
    validate_parser.add_argument(
        "--source-dir",
        "-s",
        default=os.environ.get("SOURCE_DIR", "./data/source"),
        help="ソースディレクトリのパス",
    )

    # show-fieldsコマンド
    fields_parser = subparsers.add_parser("show-fields", help="利用可能なメタデータフィールド情報を表示する")
    fields_parser.add_argument("--from-files", action="store_true", help="ファイルシステムから取得する（デフォルト: データベース）")
    fields_parser.add_argument(
        "--source-dir",
        "-s",
        default=os.environ.get("SOURCE_DIR", "./data/source"),
        help="ソースディレクトリのパス（--from-files使用時）",
    )

    # update-metadataコマンド
    update_parser = subparsers.add_parser("update-metadata", help="既存ドキュメントのメタデータのみを更新する")
    update_parser.add_argument(
        "--source-dir",
        "-s",
        default=os.environ.get("SOURCE_DIR", "./data/source"),
        help="メタデータを読み込むソースディレクトリのパス",
    )
    update_parser.add_argument("--dry-run", "-n", action="store_true", help="実際の更新を行わず、更新対象のみを表示する")

    args = parser.parse_args()

    # コマンドに応じた処理を実行
    if args.command == "clear":
        clear_index()
    elif args.command == "index":
        index_documents(args.directory, args.chunk_size, args.chunk_overlap, args.incremental)
    elif args.command == "count":
        get_document_count()
    elif args.command == "search":
        filters = parse_filters(args)
        search_documents(args.query, filters, args.limit, show_metadata=args.show_metadata)
    elif args.command == "validate-metadata":
        validate_metadata(args.source_dir)
    elif args.command == "show-fields":
        show_metadata_fields(source_dir=args.source_dir if args.from_files else None, from_database=not args.from_files)
    elif args.command == "update-metadata":
        update_metadata(args.source_dir, dry_run=args.dry_run)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
