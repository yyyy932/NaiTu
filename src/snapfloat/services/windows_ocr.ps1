param([Parameter(Mandatory=$true)][string]$ManifestPath,
      [Parameter(Mandatory=$true)][string]$ResultPath)
$ErrorActionPreference = 'Stop'
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
    [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
    [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null
    [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
    [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
    [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    function Await($operation, [Type]$type) {
        $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
        $task.GetAwaiter().GetResult()
    }
    $languages = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages)
    if ($languages.Count -eq 0) { throw 'No Windows OCR language installed. Install an OCR language in Windows language settings.' }
    $language = $languages | Where-Object { $_.LanguageTag -like 'zh-Hans*' } | Select-Object -First 1
    if (-not $language) { $language = $languages[0] }
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
    if (-not $engine) { throw 'Windows OCR engine could not be created.' }
    $tiles = Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $lines = New-Object System.Collections.Generic.List[string]
    $details = New-Object System.Collections.Generic.List[object]
    foreach ($tile in $tiles) {
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync([string]$tile.path)) ([Windows.Storage.StorageFile])
        $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $bitmap = $null
        try {
            $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            if ($bitmap.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or
                $bitmap.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) { throw 'OCR tile exceeds engine size limit.' }
            $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            foreach ($line in $result.Lines) {
                if ($line.Words.Count -eq 0) { continue }
                $top = [double]::PositiveInfinity
                $bottom = 0.0
                foreach ($word in $line.Words) {
                    $top = [Math]::Min($top, $word.BoundingRect.Y)
                    $bottom = [Math]::Max($bottom, $word.BoundingRect.Y + $word.BoundingRect.Height)
                }
                $center = ($top + $bottom) / 2 + $tile.top
                if ($center -ge $tile.keep_top -and $center -lt $tile.keep_bottom) {
                    # OCR can shift a boundary line slightly in overlapping tiles.
                    if ($details.Count -gt 0) {
                        $previous = $details[$details.Count - 1]
                        if ($previous.text -eq $line.Text -and
                            [Math]::Abs($previous.center - $center) -lt [Math]::Max(8, ($bottom - $top) * 0.6)) {
                            continue
                        }
                    }
                    $lines.Add($line.Text)
                    $words = @($line.Words | ForEach-Object {
                        @{ text = $_.Text; x = $_.BoundingRect.X; y = $_.BoundingRect.Y;
                           width = $_.BoundingRect.Width; height = $_.BoundingRect.Height }
                    })
                    $details.Add(@{ text = $line.Text; words = $words; center = $center })
                }
            }
        } finally {
            if ($bitmap) { $bitmap.Dispose() }
            $stream.Dispose()
        }
    }
    $payload = @{ text = [string]::Join("`n", $lines); lines = @($details.ToArray()); language = $language.LanguageTag } | ConvertTo-Json -Compress -Depth 6
    [IO.File]::WriteAllText($ResultPath, $payload, (New-Object Text.UTF8Encoding($false)))
} catch {
    [IO.File]::WriteAllText($ResultPath, (@{ error = $_.Exception.Message } | ConvertTo-Json -Compress),
                          (New-Object Text.UTF8Encoding($false)))
    exit 1
}
