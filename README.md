# Focus Studio 0.13 — Capture Preview

Новая отдельная версия Focus Studio с пользовательским режимом самопрослушивания Focus Capture.
Используйте обычный вход и наушники, VAC не требуется для мониторинга. Это не системное аудиоустройство.

Сохранённые профили основной версии не изменяются. В быстром режиме RNNoise/VAD, деклик, жёсткий лимитер и LoudMax обходятся без изменения сохранённых параметров. В полном используется исходная цепочка LocalVoice.

## Сборка

Windows x64, CPython 3.11 x64 (pip, Tcl/Tk), Visual Studio 2022 Build Tools (C++), Inno Setup 6.

    powershell -NoProfile -File ./prepare-runtime.ps1
    powershell -NoProfile -File ./build.ps1 -Runtime ./runtime -OutputDir ./Rebuilt

Сценарий компилирует общие с Focus Capture DSP-компоненты и отдельный установщик Preview. Встроен отдельный mutex трея и отдельное хранилище настроек, основной Focus не заменяется.

Проверки src/test_capture_monitor.py, src/test_route.py, src/test.py используют фиктивные устройства и синтетический сигнал. Никаких записей, профилей и сторонних личных DLL в архиве нет.
Отдельный исходник экспериментального APO сохранён в experimental/focus-capture для будущего системного выпуска. См. CAPTURE-PREVIEW-RU.txt.

Third-party licensing and source links: [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
