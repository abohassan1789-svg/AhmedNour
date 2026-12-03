Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database

Private Sub a2_AfterUpdate()
'Me.a20 = DLookup("[numberloha]", "bInformationCaptin", "[id]=" & [a2])
End Sub

Private Sub btnEDIT_Click()
Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.a1.Enabled = True
Me.a1.Locked = False
Me.a2.Enabled = True
Me.a2.Locked = False
Me.a3.Enabled = True
Me.a3.Locked = False
Me.a4.Enabled = True
Me.a4.Locked = False

Me.a5.Enabled = True
Me.a5.Locked = False
Me.a6.Enabled = True
Me.a6.Locked = False
Me.a7.Enabled = True
Me.a7.Locked = False

End Sub

Private Sub btnnew_Click()


End Sub

Private Sub btnSave_Click()
On Error Resume Next


Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.a1.Enabled = False
Me.a1.Locked = True
Me.a2.Enabled = False
Me.a2.Locked = True
Me.a3.Enabled = False
Me.a3.Locked = True
Me.a4.Enabled = False
Me.a4.Locked = True

Me.a5.Enabled = False
Me.a5.Locked = True
Me.a6.Enabled = False
Me.a6.Locked = True
Me.a7.Enabled = False
Me.a7.Locked = True



End Sub

Private Sub BtnUndo_Click()
Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.a1.Enabled = False
Me.a1.Locked = True
Me.a2.Enabled = False
Me.a2.Locked = True
Me.a3.Enabled = False
Me.a3.Locked = True
Me.a4.Enabled = False
Me.a4.Locked = True
Me.a5.Enabled = False
Me.a5.Locked = True
Me.a6.Enabled = False
Me.a6.Locked = True
Me.a7.Enabled = False
Me.a7.Locked = True


Me.Undo
End Sub

Private Sub C1_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub Command176_Click()
If MsgBox("هل تريد  الحذف  ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            Me.a1.Enabled = False
Me.a1.Enabled = False
Me.a1.Locked = True
Me.a2.Enabled = False
Me.a2.Locked = True
Me.a3.Enabled = False
Me.a3.Locked = True
Me.a4.Enabled = False
Me.a4.Locked = True
Me.a5.Enabled = False
Me.a5.Locked = True

Me.a5.Enabled = False
Me.a5.Locked = True
Me.a6.Enabled = False
Me.a6.Locked = True
Me.a7.Enabled = False
Me.a7.Locked = True
  
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "تأكد من البيانات"
       End If
End Sub



Private Sub Command236_Click()
On Error Resume Next
DoCmd.OpenReport "kash3", acViewPreview
End Sub

Private Sub Command237_Click()
On Error Resume Next
DoCmd.OpenReport "kash3", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command234_Click()
Dim fdialog As Office.fileDialog
Dim filepath As String
Set fdialog = Application.fileDialog(msoFileDialogFilePicker)
With fdialog
.Title = "select image"
.AllowMultiSelect = False
.Filters.Clear
.Filters.add "imagefile", "*.jpg;*.bmb; *.png"

        If .Show Then
        filepath = .SelectedItems(1)
        [imagepath] = filepath
        Else
        Exit Sub
        End If
  End With
End Sub

Private Sub Command348_Click()

End Sub

Private Sub Command421_Click()
If MsgBox("هل تريد الخروج?", vbYesNo, "تأكيد الخروج") = vbYes Then
   If Me.Dirty = True Then
   
   If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
    Me.Undo
    DoCmd.Close
   
    
     Else
      DoCmd.Save
      DoCmd.Close
       
      

  End If
  Else
   DoCmd.Close
   
   
     
  End If
   Else
 
   Me.a1.SetFocus
   
End If
End Sub

Private Sub Form_Error(DataErr As Integer, Response As Integer)
On Error Resume Next
If DataErr = 2237 Then
Response = acDataErrContinue
MsgBox "هذا الخيار لا يوجد في القائمة عليك الإختيار من القائمة", vbCritical, "تنبيه"
End If
If DataErr = 2113 Then
Response = acDataErrContinue
MsgBox "صيغة التاريخ غير صحيحه عليك كتابة التاريخ بصيغة صحيحه مثل 2023/1/1", vbCritical, "تنبيه"
End If
End Sub

Private Sub sr1_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub sr2_Click()
DoCmd.Requery
End Sub