$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$methods=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1}
$generic=$methods | Where-Object {$_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'} | Select-Object -First 1
$action=$methods | Where-Object {-not $_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'} | Select-Object -First 1
function Wait-IntakeOperation($op,$type){
  $task=$generic.MakeGenericMethod($type).Invoke($null,@($op))
  $task.GetAwaiter().GetResult()
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if(-not $engine){throw 'No local OCR language'}
function Read-IntakeBitmap($stream){
  $decoder=Wait-IntakeOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  if([long]$decoder.PixelWidth*$decoder.PixelHeight -gt 22000000){throw 'Image too large'}
  $bmp=Wait-IntakeOperation ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,[Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
  try {
    $result=Wait-IntakeOperation ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    foreach($line in $result.Lines){[Console]::WriteLine($line.Text)}
  } finally {$bmp.Dispose()}
}
$inputBytes=[System.IO.MemoryStream]::new()
[Console]::OpenStandardInput().CopyTo($inputBytes)
$inputBytes.Position=0
$data=[System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($inputBytes)
if ($env:CP_OCR_PAGES){
  $pdf=Wait-IntakeOperation ([Windows.Data.Pdf.PdfDocument]::LoadFromStreamAsync($data)) ([Windows.Data.Pdf.PdfDocument])
  foreach($num in $env:CP_OCR_PAGES.Split(',')){
    $page=$pdf.GetPage([int]$num)
    $stream=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    try {
      $options=New-Object Windows.Data.Pdf.PdfPageRenderOptions
      $scale=2000/[Math]::Max($page.Size.Width,$page.Size.Height)
      $options.DestinationWidth=[uint32]($page.Size.Width*$scale)
      $options.DestinationHeight=[uint32]($page.Size.Height*$scale)
      $task=$action.Invoke($null,@($page.RenderToStreamAsync($stream,$options)))
      $null=$task.GetAwaiter().GetResult()
      $stream.Seek(0)
      [Console]::WriteLine('@@PAGE@@'+$num)
      Read-IntakeBitmap $stream
    } finally {$stream.Dispose();$page.Dispose()}
  }
} else { Read-IntakeBitmap $data }
$data.Dispose()
