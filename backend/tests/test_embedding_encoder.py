import os
import sys
from unittest import TestCase
from unittest.mock import Mock, call, patch

import numpy as np

from embeddings.config import BACKEND_DIR, EmbeddingConfig
from embeddings.encoder import BGE_QUERY_PREFIX, EmbeddingEncoder


class ConfigTests(TestCase):
    @patch("embeddings.config.load_dotenv")
    @patch.dict(os.environ, clear=True)
    def test_defaults_and_env_overrides(self, load):
        self.assertEqual(EmbeddingConfig.from_env(), EmbeddingConfig())
        load.assert_called_once_with(BACKEND_DIR / ".env")
        os.environ.update(
            EMBEDDING_DEVICE=" CPU ",
            EMBEDDING_BATCH_SIZE="4",
            EMBEDDING_INDEX_PATH="test/index.npz",
        )
        config = EmbeddingConfig.from_env()
        self.assertEqual(config.device, "cpu")
        self.assertEqual(config.batch_size, 4)
        self.assertEqual(config.index_path, BACKEND_DIR / "test/index.npz")

    def test_invalid_config(self):
        for key, value in (
            ("DEVICE", "gpu"), ("BATCH_SIZE", "-1"), ("BATCH_SIZE", "abc"),
            ("MODEL", " "), ("INDEX_PATH", ".env"),
        ):
            with self.subTest(key=key, value=value), patch.dict(
                os.environ, {"EMBEDDING_" + key: value}, clear=True
            ), patch("embeddings.config.load_dotenv"), self.assertRaisesRegex(
                ValueError, "EMBEDDING_" + key
            ):
                EmbeddingConfig.from_env()


class EncoderTests(TestCase):
    def setUp(self):
        self.torch = Mock()
        self.torch.cuda.DeferredCudaCallError = type("DeferredCudaCallError", (Exception,), {})
        self.available = self.torch.cuda.is_available
        self.available.return_value = True
        modules = patch.dict(sys.modules, torch=self.torch)
        modules.start()
        self.addCleanup(modules.stop)
        loader = patch("embeddings.encoder._load_model")
        self.load = loader.start()
        self.addCleanup(loader.stop)
        self.config = EmbeddingConfig()
        self.encoder = EmbeddingEncoder(self.config)
        self.result = np.array([[0.6, 0.8]], dtype=np.float32)
        self.load.return_value.encode.return_value = self.result

    def test_auto_prefers_gpu_and_reuses_model_with_query_only_prefix(self):
        self.load.assert_not_called()
        self.encoder.encode(["书名：测试"])
        self.load.return_value.encode.assert_called_once_with(
            ["书名：测试"], batch_size=8, convert_to_numpy=True,
            normalize_embeddings=True, show_progress_bar=False,
        )
        np.testing.assert_equal(self.encoder.encode_query(" 测试 "), self.result[0])
        self.load.assert_called_once_with(self.config, "cuda")
        self.assertEqual(self.load.return_value.encode.call_args.args[0], [BGE_QUERY_PREFIX + "测试"])
        self.assertEqual(self.encoder.device, "cuda")

    def test_auto_uses_cpu_when_gpu_is_unavailable_or_detection_fails(self):
        self.available.return_value = False
        self.encoder.encode_query("测试")
        self.load.assert_called_once_with(self.config, "cpu")
        self.available.side_effect = RuntimeError("driver error")
        with self.assertLogs("embeddings.encoder", level="WARNING"):
            other = EmbeddingEncoder(self.config)
            other.encode_query("测试")
        self.assertEqual(other.device, "cpu")

    def test_auto_retries_on_cpu_after_cuda_load_failure(self):
        self.load.side_effect = [RuntimeError("CUDA error"), self.load.return_value]
        with self.assertLogs("embeddings.encoder", level="WARNING"):
            np.testing.assert_equal(self.encoder.encode(["a"]), self.result)
        self.assertEqual(self.load.call_args_list, [call(self.config, "cuda"), call(self.config, "cpu")])

    def test_deferred_driver_error_uses_cpu_before_loading_model(self):
        self.torch.cuda.init.side_effect = self.torch.cuda.DeferredCudaCallError("init")
        with self.assertLogs("embeddings.encoder", level="WARNING"):
            self.encoder.encode_query("测试")
        self.load.assert_called_once_with(self.config, "cpu")

    def test_oom_retries_whole_batch_and_stays_on_cpu(self):
        gpu = Mock()
        gpu.encode.side_effect = RuntimeError("CUDA out of memory")
        cpu = self.load.return_value
        self.load.side_effect = [gpu, cpu]
        with self.assertLogs("embeddings.encoder", level="WARNING"):
            self.encoder.encode(["a", "b"])
        self.assertEqual(gpu.encode.call_args, cpu.encode.call_args)
        self.encoder.encode_query("测试")
        self.assertEqual(self.encoder.device, "cpu")
        self.assertEqual(self.load.call_count, 2)
        self.assertEqual(cpu.encode.call_count, 2)

    def test_explicit_devices_and_cpu_failures_are_respected(self):
        cpu = EmbeddingEncoder(EmbeddingConfig(device="cpu"))
        self.load.return_value.encode.side_effect = RuntimeError("CPU failure")
        with self.assertRaisesRegex(RuntimeError, "CPU failure"):
            cpu.encode(["a"])
        self.available.assert_not_called()
        self.available.return_value = False
        with self.assertRaisesRegex(RuntimeError, "CUDA 不可用"):
            EmbeddingEncoder(EmbeddingConfig(device="cuda")).encode(["a"])
        self.available.return_value = True
        self.load.side_effect = RuntimeError("CUDA error")
        with self.assertRaisesRegex(RuntimeError, "CUDA error"):
            EmbeddingEncoder(EmbeddingConfig(device="cuda")).encode(["a"])

    def test_empty_query_does_not_load_model(self):
        with self.assertRaises(ValueError):
            self.encoder.encode_query("  ")
        self.load.assert_not_called()
