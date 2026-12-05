' =====================================================================================================
' التقرير RDashboard1Print — طباعة «لوحة المؤشرات · داشبورد 1» وPDF: صورة اللوحة كما هي (A4 أفقي).
' يلتقط النموذج FDashboard1 صورته ويضع مسارها في TempVars("DashShot") قبل فتح التقرير.
' =====================================================================================================

Private Sub Report_Open(Cancel As Integer)
    On Error Resume Next
    With Me.Printer
        .PaperSize = acPRPSA4
        .Orientation = acPRORLandscape
        .TopMargin = 340
        .BottomMargin = 340
        .LeftMargin = 340
        .RightMargin = 340
    End With
    Me.imgShot.Picture = Nz(TempVars("DashShot"), "")
End Sub
