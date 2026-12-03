Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database





Private Sub a1_DblClick(Cancel As Integer)
On Error Resume Next
DoCmd.OpenForm "d3"
End Sub

Private Sub a2_DblClick(Cancel As Integer)
On Error Resume Next
DoCmd.OpenForm "d2"
End Sub

Private Sub Command11_Click()
If Me.h = 1 Then
On Error Resume Next
DoCmd.OpenReport "RepPur", acViewPreview
DoCmd.RunCommand acCmdPrint
End If
If Me.h = 3 Then
On Error Resume Next
DoCmd.OpenReport "RepTashHour", acViewPreview
DoCmd.RunCommand acCmdPrint
End If
If Me.h = 4 Then
On Error Resume Next
DoCmd.OpenReport "UniteSales", acViewPreview
DoCmd.RunCommand acCmdPrint
End If
If Me.h = 5 Then
On Error Resume Next
DoCmd.OpenReport "AccAgent", acViewPreview
DoCmd.RunCommand acCmdPrint
End If
If Me.h = 6 Then
On Error Resume Next
DoCmd.OpenReport "RepExpenses", acViewPreview
DoCmd.RunCommand acCmdPrint
End If
If Me.h = 7 Then
On Error Resume Next
DoCmd.OpenReport "AccWORker", acViewPreview
DoCmd.RunCommand acCmdPrint
End If

If Me.h = 8 Then
On Error Resume Next
DoCmd.OpenReport "AccBank", acViewPreview
DoCmd.RunCommand acCmdPrint
End If

If Me.h = 9 Then
On Error Resume Next
DoCmd.OpenReport "AccSUp2", acViewPreview
DoCmd.RunCommand acCmdPrint
End If



If Me.h = 11 Then
On Error Resume Next
DoCmd.OpenReport "ACCCUS", acViewPreview
DoCmd.RunCommand acCmdPrint
End If

If Me.h = 12 Then
On Error Resume Next
DoCmd.OpenReport "ACCCus2", acViewPreview
DoCmd.RunCommand acCmdPrint
End If

If Me.h = 10 Then
On Error Resume Next
DoCmd.OpenReport "TotalCus", acViewPreview
DoCmd.RunCommand acCmdPrint
End If

If Me.h = 13 Then
On Error Resume Next
DoCmd.OpenReport "HissapEng", acViewPreview
DoCmd.RunCommand acCmdPrint
End If

End Sub

Private Sub Command6_Click()

End Sub

Private Sub Command52_Click()

End Sub

Private Sub Command8_Click()
If Me.h = 1 Then
On Error Resume Next
DoCmd.OpenReport "RepPur", acViewPreview
  DoCmd.OutputTo acOutputReport, "RepPur", acFormatPDF, , True, , , acExportQualityPrint
End If
If Me.h = 3 Then
On Error Resume Next
DoCmd.OpenReport "RepTashHour", acViewPreview
End If
If Me.h = 4 Then
On Error Resume Next
DoCmd.OpenReport "UniteSales", acViewPreview
  DoCmd.OutputTo acOutputReport, "UniteSales", acFormatPDF, , True, , , acExportQualityPrint
End If
If Me.h = 5 Then
On Error Resume Next
DoCmd.OpenReport "AccAgent", acViewPreview
 DoCmd.OutputTo acOutputReport, "AccAgent", acFormatPDF, , True, , , acExportQualityPrint
End If
If Me.h = 6 Then
On Error Resume Next
DoCmd.OpenReport "RepExpenses", acViewPreview
  DoCmd.OutputTo acOutputReport, "RepExpenses", acFormatPDF, , True, , , acExportQualityPrint
End If

If Me.h = 7 Then
On Error Resume Next
DoCmd.OpenReport "AccWORker", acViewPreview
  DoCmd.OutputTo acOutputReport, "AccWORker", acFormatPDF, , True, , , acExportQualityPrint
End If

If Me.h = 8 Then
On Error Resume Next
DoCmd.OpenReport "AccBank", acViewPreview
DoCmd.OutputTo acOutputReport, "AccBank", acFormatPDF, , True, , , acExportQualityPrint
End If

If Me.h = 9 Then
On Error Resume Next
DoCmd.OpenReport "AccSUp2", acViewPreview
  DoCmd.OutputTo acOutputReport, "AccSUp2", acFormatPDF, , True, , , acExportQualityPrint
End If



If Me.h = 11 Then
On Error Resume Next
DoCmd.OpenReport "ACCCUS", acViewPreview
  DoCmd.OutputTo acOutputReport, "ACCCUS", acFormatPDF, , True, , , acExportQualityPrint
End If

If Me.h = 12 Then
On Error Resume Next
DoCmd.OpenReport "ACCCus2", acViewPreview
  DoCmd.OutputTo acOutputReport, "ACCCus2", acFormatPDF, , True, , , acExportQualityPrint
End If

If Me.h = 10 Then
On Error Resume Next
DoCmd.OpenReport "TotalCus", acViewPreview
 DoCmd.OutputTo acOutputReport, "TotalCus", acFormatPDF, , True, , , acExportQualityPrint
End If

If Me.h = 13 Then
On Error Resume Next
DoCmd.OpenReport "HissapEng", acViewPreview
  DoCmd.OutputTo acOutputReport, "HissapEng", acFormatPDF, , True, , , acExportQualityPrint
End If

End Sub

Private Sub CuMost_AfterUpdate()

End Sub




Private Sub O1_Click()
On Error Resume Next
Me.O4 = ""
Me.O6 = ""
Me.O10 = ""
Me.O8 = ""
Me.o5 = ""
Me.O7 = ""
Me.O9 = ""
Me.O11 = ""
Me.O10 = ""
Me.o13 = ""
Me.o1 = True
Me.h = 1
Me.L11.Visible = False
Me.a2.Visible = False

Me.lp.Visible = True
Me.txtp.Visible = True


Me.l10.Visible = True
Me.st1.Visible = True
Me.l20.Visible = True
Me.a3.Visible = True
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False

Me.lPaid.Visible = True
Me.Tpaid.Visible = True

Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub







Private Sub O10_Click()
On Error Resume Next
Me.O4 = ""
Me.o1 = ""
Me.o13 = ""
Me.O6 = ""
Me.O8 = ""
Me.o5 = ""
Me.O7 = ""
Me.O9 = ""
Me.O11 = ""
Me.O10 = True
Me.h = 10
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.st1.Visible = False
Me.l20.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O11_Click()
Me.O4 = ""
Me.o1 = ""
Me.o13 = ""
Me.O6 = ""
Me.O8 = ""
Me.o5 = ""
Me.O7 = ""
Me.O9 = ""
Me.O10 = ""
Me.O11 = True
Me.h = 11
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = False
Me.st1.Visible = False
Me.l20.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False
Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O12_Click()

End Sub

Private Sub O13_Click()
On Error Resume Next
Me.O4 = ""
Me.o1 = ""
Me.O7 = ""
Me.O9 = ""
Me.O8 = ""
Me.o5 = ""
Me.O6 = ""
Me.O11 = ""
Me.O10 = ""
Me.o13 = True
Me.h = 13
Me.L11.Visible = True
Me.a2.Visible = True
Me.l10.Visible = False
Me.st1.Visible = False
Me.l20.Visible = False
Me.a3.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False
Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub o14_Click()

End Sub





Private Sub O4_Click()
On Error Resume Next
Me.O10 = ""
Me.o1 = ""
Me.o13 = ""
Me.O6 = ""
Me.o5 = ""
Me.O8 = ""
Me.O7 = ""
Me.O9 = ""
Me.O11 = ""
Me.O4 = True
Me.h = 4
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = False
Me.st1.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.l20.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False
Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O5_Click()
On Error Resume Next
On Error Resume Next
Me.O4 = ""
Me.o1 = ""
Me.O6 = ""
Me.O10 = ""
Me.O8 = ""
Me.O9 = ""
Me.O7 = ""
Me.O11 = ""
Me.o5 = True
Me.h = 5
Me.o13 = ""
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = False
Me.st1.Visible = False
Me.l20.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = True
Me.Shop.Visible = True
Me.lPaid.Visible = False
Me.Tpaid.Visible = False
Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O6_Click()
On Error Resume Next

Me.O4 = ""
Me.o1 = ""
Me.o13 = ""
Me.O10 = ""
Me.o5 = ""
Me.O8 = ""
Me.O7 = ""
Me.O9 = ""
Me.O11 = ""
Me.O6 = True
Me.h = 6
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = False
Me.st1.Visible = False
Me.l20.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = True
Me.CO1.Visible = True
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False

Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O7_Click()
On Error Resume Next
Me.O4 = ""
Me.o1 = ""
Me.O6 = ""
Me.O10 = ""
Me.O8 = ""
Me.O9 = ""
Me.O11 = ""
Me.o5 = ""
Me.O7 = True
Me.o13 = ""
Me.h = 7
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = False
Me.st1.Visible = False
Me.l20.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False

Me.lp.Visible = False
Me.txtp.Visible = False

Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False

Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O8_Click()
On Error Resume Next
Me.O4 = ""
Me.o1 = ""
Me.O7 = ""
Me.O6 = ""
Me.O10 = ""
Me.O7 = ""
Me.o5 = ""
Me.O9 = ""
Me.O11 = ""
Me.O8 = True
Me.h = 8
Me.o13 = ""
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = True
Me.st1.Visible = True
Me.l20.Visible = False
Me.a3.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = True
Me.Shop.Visible = True
Me.lPaid.Visible = False
Me.Tpaid.Visible = False

Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub

Private Sub O9_Click()
On Error Resume Next
Me.O4 = ""
Me.o1 = ""
Me.O6 = ""
Me.O10 = ""
Me.O8 = ""
Me.o5 = ""
Me.O7 = ""
Me.O11 = ""
Me.O9 = True
Me.h = 9
Me.o13 = ""
Me.L11.Visible = False
Me.a2.Visible = False
Me.l10.Visible = True
Me.st1.Visible = True
Me.l20.Visible = False
Me.a3.Visible = False
Me.lp.Visible = False
Me.txtp.Visible = False
Me.a4.Visible = False
Me.l2.Visible = False
Me.l9.Visible = False
Me.a1.Visible = False
Me.CO.Visible = False
Me.CO1.Visible = False
Me.Label156.Visible = False
Me.Shop.Visible = False
Me.lPaid.Visible = False
Me.Tpaid.Visible = False

Me.TProject.Visible = True
Me.Lproject.Visible = True
End Sub


Private Sub st1_DblClick(Cancel As Integer)
DoCmd.OpenForm "d4"
End Sub