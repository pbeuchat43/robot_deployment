// Copyright (c) 2026 Paul N. Beuchat. MIT License.
#include <sl/Camera.hpp>

#include <iostream>

int main(int argc, char** argv) {
  if (argc != 2) {
    std::cerr << "Supply the absolute path to the pinned SDK-native ONNX model.\n";
    return 2;
  }
  // The camera provider uses the SDK's default cache shape and GPU. The
  // selected fixed-shape model still uses its own input resolution.
  const auto result = sl::optimizeCustomAIModel(argv[1], sl::Resolution(512, 512), 0);
  std::cout << "ZED native ONNX optimization: " << result << '\n';
  return result == sl::ERROR_CODE::SUCCESS ? 0 : 1;
}
