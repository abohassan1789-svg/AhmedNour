Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Private Sub sr2_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub a1_AfterUpdate()
Me.r1.Requery
End Sub

Private Sub Command236_Click()
On Error Resume Next
DoCmd.OpenReport "AccProject", acViewPreview
End Sub

Private Sub Command237_Click()
On Error Resume Next
DoCmd.OpenReport "AccProject", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command366_Click()
On Error Resume Next
DoCmd.OpenReport "ReportPaidPr", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub