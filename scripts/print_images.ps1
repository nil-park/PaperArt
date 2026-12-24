param(
    [Parameter(Mandatory = $true)]
    [string]$PrinterName,

    [Parameter(Mandatory = $true)]
    [string[]]$Images,

    [double]$WidthMm = 297.0,
    [double]$HeightMm = 210.0,
    [switch]$Landscape,
    [switch]$DryRun,
    [string]$JobName = "PaperArt Clicker",
    [string]$PrintToFile = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$resolvedImages = @()
foreach ($imgPath in $Images) {
    $full = (Resolve-Path -Path $imgPath).Path
    $resolvedImages += $full
}

$pd = New-Object System.Drawing.Printing.PrintDocument
$pd.DocumentName = $JobName
$pd.PrinterSettings.PrinterName = $PrinterName
if (-not $pd.PrinterSettings.IsValid) {
    throw "Printer is not valid or not found: $PrinterName"
}

if ($PrintToFile -ne "") {
    $pd.PrinterSettings.PrintToFile = $true
    $pd.PrinterSettings.PrintFileName = $PrintToFile
}

$a4 = $pd.PrinterSettings.PaperSizes | Where-Object { $_.Kind -eq [System.Drawing.Printing.PaperKind]::A4 } | Select-Object -First 1
if ($null -ne $a4) {
    $pd.DefaultPageSettings.PaperSize = $a4
}

# Always keep driver in Portrait and rotate landscape images 90 deg in software.
# This avoids driver-specific Landscape/PrintableArea quirks (e.g., Microsoft IPP Class Driver).
$rotateForPortrait = [bool]$Landscape -and ($WidthMm -gt $HeightMm)
$pd.DefaultPageSettings.Landscape = $false
$pd.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins(0, 0, 0, 0)
$pd.OriginAtMargins = $false

if ($DryRun) {
    $pd.PrintController = New-Object System.Drawing.Printing.PreviewPrintController
} else {
    $pd.PrintController = New-Object System.Drawing.Printing.StandardPrintController
}

$targetW = if ($rotateForPortrait) { $HeightMm / 25.4 * 100.0 } else { $WidthMm / 25.4 * 100.0 }
$targetH = if ($rotateForPortrait) { $WidthMm / 25.4 * 100.0 } else { $HeightMm / 25.4 * 100.0 }

$script:pageIndex = 0
$pd.add_PrintPage({
    param($sender, $e)
    $path = $resolvedImages[$script:pageIndex]
    $img = [System.Drawing.Image]::FromFile($path)
    try {
        if ($rotateForPortrait) {
            $img.RotateFlip([System.Drawing.RotateFlipType]::Rotate90FlipNone)
        }
        $g = $e.Graphics
        $g.PageUnit = [System.Drawing.GraphicsUnit]::Display  # 1/100 inch
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
        $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality

        # Compensate hardware non-printable offset so (0, 0) maps to the physical paper corner.
        $hx = [single]$e.PageSettings.HardMarginX
        $hy = [single]$e.PageSettings.HardMarginY

        if ($DryRun) {
            [Console]::WriteLine(("PAGE={0} IMAGE={1} ROT={2} PX={3}x{4} BOUNDS={5}x{6} HARD={7},{8} CLIP={9} TARGET={10:F2}x{11:F2}" -f `
                ($script:pageIndex + 1), (Split-Path $path -Leaf), $rotateForPortrait, $img.Width, $img.Height, `
                $e.PageBounds.Width, $e.PageBounds.Height, $hx, $hy, `
                $g.VisibleClipBounds.ToString(), $targetW, $targetH))
        }

        $state = $g.Save()
        $g.TranslateTransform(-$hx, -$hy)
        $dest = New-Object System.Drawing.RectangleF(0, 0, [single]$targetW, [single]$targetH)
        $g.DrawImage($img, $dest)
        $g.Restore($state)
    } finally {
        $img.Dispose()
    }

    $script:pageIndex++
    $e.HasMorePages = ($script:pageIndex -lt $resolvedImages.Count)
})

$pd.Print()
if ($DryRun) {
    Write-Output "DRY_RUN_OK printer=$PrinterName pages=$($resolvedImages.Count)"
} else {
    Write-Output "PRINTED_OK printer=$PrinterName pages=$($resolvedImages.Count)"
}
