# Third-party notices

VictusFlow is built on, or works with, the following projects.

## PieFlow (included: interface code)

VictusFlow's dashboard and recording overlay are based on the open-source PieFlow
interface: https://github.com/shivankoctupie/pieflow

PieFlow is distributed under the MIT License. Its copyright notice and license
text are reproduced here as the license requires:

```
MIT License

Copyright (c) 2026 Shivank Goura

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Satoshi font (included: renderer/fonts)

The Satoshi typeface by Indian Type Foundry, distributed through Fontshare, is
bundled in `renderer/fonts` and used under the Fontshare free font license. See
https://www.fontshare.com for the license terms.

## Included in the Windows installer

The installer bundles these so VictusFlow works right after installing. Their own
license texts are included next to them (`engines/whisper/LICENSE-whisper.cpp.txt` and
`models/LICENSE-openai-whisper.txt` in the app's resources folder).

- **whisper.cpp** (`whisper-cli.exe` and its DLLs), MIT License: https://github.com/ggml-org/whisper.cpp
- **Whisper `base` model** (`ggml-base.bin`, converted for whisper.cpp), originally released by OpenAI under the MIT License: https://github.com/openai/whisper
- **Electron**, MIT License, and the packaging tools **PyInstaller** and **electron-builder**.

## Not included, used at runtime

- **Ollama** (optional), MIT License: https://ollama.com
