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
    [string]$PrintToFile = "",
    [string]$MediaType = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

function Read-DevModeBytes([IntPtr]$hGlobal) {
    if (-not ("PaperArtNative.GlobalMem" -as [type])) {
        Add-Type -Namespace PaperArtNative -Name GlobalMem -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
public static extern System.UIntPtr GlobalSize(System.IntPtr hMem);
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
public static extern System.IntPtr GlobalLock(System.IntPtr hMem);
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
[return: System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.Bool)]
public static extern bool GlobalUnlock(System.IntPtr hMem);
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
public static extern System.IntPtr GlobalFree(System.IntPtr hMem);
'@
    }
    $size = [int][PaperArtNative.GlobalMem]::GlobalSize($hGlobal).ToUInt64()
    if ($size -le 0) {
        throw "Failed to read DEVMODE size from HGLOBAL."
    }
    $ptr = [PaperArtNative.GlobalMem]::GlobalLock($hGlobal)
    if ($ptr -eq [IntPtr]::Zero) {
        throw "Failed to lock DEVMODE HGLOBAL."
    }
    try {
        $bytes = New-Object byte[] $size
        [System.Runtime.InteropServices.Marshal]::Copy($ptr, $bytes, 0, $size)
        return ,$bytes
    } finally {
        [void][PaperArtNative.GlobalMem]::GlobalUnlock($hGlobal)
    }
}

function Get-MediaTypeFromPrintTicketXml([string]$xmlText) {
    $m = [regex]::Match(
        $xmlText,
        '<psf:Feature name="psk:PageMediaType">.*?<psf:Option name="([^"]+)"',
        [System.Text.RegularExpressions.RegexOptions]::Singleline
    )
    if ($m.Success) { return $m.Groups[1].Value }
    return ""
}

function Apply-JobMediaType([System.Drawing.Printing.PrintDocument]$doc, [string]$printerName, [string]$mediaType) {
    Add-Type -AssemblyName System.Printing
    Add-Type -AssemblyName ReachFramework

    $server = New-Object System.Printing.LocalPrintServer
    $queue = $server.GetPrintQueue($printerName)
    $conv = New-Object System.Printing.Interop.PrintTicketConverter($printerName, $queue.ClientPrintSchemaVersion)
    try {
        $capsStream = $queue.GetPrintCapabilitiesAsXml()
        $cr = New-Object System.IO.StreamReader($capsStream)
        $capsXml = $cr.ReadToEnd()
        $cr.Dispose()
        $capsStream.Dispose()

        $capsDoc = New-Object System.Xml.XmlDocument
        $capsDoc.LoadXml($capsXml)
        $nsm = New-Object System.Xml.XmlNamespaceManager($capsDoc.NameTable)
        $nsm.AddNamespace("psf", "http://schemas.microsoft.com/windows/2003/08/printing/printschemaframework")
        $escapedMedia = [System.Security.SecurityElement]::Escape($mediaType)
        $matchedOpt = $capsDoc.SelectNodes("//psf:Feature[@name='psk:PageMediaType']/psf:Option", $nsm) | Where-Object { $_.GetAttribute("name") -eq $mediaType } | Select-Object -First 1
        if ($null -eq $matchedOpt) {
            throw "Requested MediaType '$mediaType' is not supported by printer '$printerName'."
        }

        $nsAttr = ""
        if ($mediaType.Contains(":")) {
            $prefix = $mediaType.Split(":")[0]
            if ($prefix -notin @("psk", "psf", "xsi", "xsd")) {
                $uri = $capsDoc.DocumentElement.GetAttribute("xmlns:$prefix")
                if (-not $uri) {
                    throw "Namespace URI not found for prefix '$prefix' in printer capabilities."
                }
                $escapedUri = [System.Security.SecurityElement]::Escape($uri)
                $nsAttr = " xmlns:$prefix=`"$escapedUri`""
            }
        }

        $deltaXml = (
            '<?xml version="1.0" encoding="utf-8"?>' +
            '<psf:PrintTicket version="1" ' +
            'xmlns:psf="http://schemas.microsoft.com/windows/2003/08/printing/printschemaframework" ' +
            'xmlns:psk="http://schemas.microsoft.com/windows/2003/08/printing/printschemakeywords"' +
            $nsAttr + '>' +
            '<psf:Feature name="psk:PageMediaType">' +
            "<psf:Option name=`"$escapedMedia`"/>" +
            '</psf:Feature></psf:PrintTicket>'
        )
        $ms = New-Object System.IO.MemoryStream(,([System.Text.Encoding]::UTF8.GetBytes($deltaXml)))
        try {
            $deltaPt = New-Object System.Printing.PrintTicket($ms)
        } finally {
            $ms.Dispose()
        }

        $merged = $queue.MergeAndValidatePrintTicket($queue.UserPrintTicket, $deltaPt).ValidatedPrintTicket
        $dmBytes = $conv.ConvertPrintTicketToDevMode($merged, [System.Printing.Interop.BaseDevModeType]::UserDefault)
        $hglobal = [System.Runtime.InteropServices.Marshal]::AllocHGlobal($dmBytes.Length)
        try {
            [System.Runtime.InteropServices.Marshal]::Copy($dmBytes, 0, $hglobal, $dmBytes.Length)
            $doc.PrinterSettings.SetHdevmode($hglobal)
            $doc.DefaultPageSettings.SetHdevmode($hglobal)
        } finally {
            [System.Runtime.InteropServices.Marshal]::FreeHGlobal($hglobal)
        }
        return $conv
    } catch {
        $conv.Dispose()
        throw
    } finally {
        $queue.Dispose()
        $server.Dispose()
    }
}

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

$mediaConv = $null
if ($MediaType -ne "") {
    $mediaConv = Apply-JobMediaType $pd $PrinterName $MediaType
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

if ($null -ne $mediaConv) {
    try {
        $hBack = $pd.PrinterSettings.GetHdevmode($pd.DefaultPageSettings)
        try {
            $dmBack = Read-DevModeBytes $hBack
        } finally {
            [void][PaperArtNative.GlobalMem]::GlobalFree($hBack)
        }
        $ptBack = $mediaConv.ConvertDevModeToPrintTicket($dmBack)
        $bs = $ptBack.GetXmlStream()
        $br = New-Object System.IO.StreamReader($bs)
        $backXml = $br.ReadToEnd()
        $br.Dispose()
        $bs.Dispose()
        $effectiveMedia = Get-MediaTypeFromPrintTicketXml $backXml
        Write-Output "MEDIA_REQUESTED=$MediaType MEDIA_EFFECTIVE=$effectiveMedia"
        if ($effectiveMedia -ne $MediaType) {
            throw "MediaType did not persist after DEVMODE roundtrip: requested='$MediaType', effective='$effectiveMedia'."
        }
    } finally {
        $mediaConv.Dispose()
    }
}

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
