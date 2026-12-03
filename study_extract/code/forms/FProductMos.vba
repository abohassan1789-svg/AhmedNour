Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False


Private Sub a1_AfterUpdate()
On Error Resume Next
[cd1] = [id]
End Sub

Private Sub btn1_Click()
On Error Resume Next
Me.btn3.Enabled = False
Me.btn1.Enabled = False
Me.btnsavecat.Enabled = True
Me.btnundocat.Enabled = True
Me.a1.Enabled = True
Me.a1.Locked = False


Me.a4.Enabled = True
Me.a4.Locked = False


DoCmd.GoToRecord , , acNewRec
End Sub

Private Sub btn3_Click()
On Error Resume Next
Me.btn3.Enabled = False
Me.btn1.Enabled = False
Me.btnsavecat.Enabled = True
Me.btnundocat.Enabled = True
Me.a1.Enabled = True
Me.a1.Locked = False

Me.a4.Enabled = True
Me.a4.Locked = False

End Sub

Private Sub btnexit_Click()
On Error Resume Next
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
 
   Me.sr2.SetFocus
   
End If

End Sub

Private Sub btnsavecat_Click()
On Error GoTo handel:
If IsNull(Me.a1) Then
MsgBox "يجب ادخال اسم الصنف ", vbCritical, "حقل مطلوب"
Me.a1.SetFocus
Exit Sub
End If



   If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
    DoCmd.CancelEvent
    
     
    
    Else
    Me.btn3.Enabled = True
Me.btn1.Enabled = True
Me.btnsavecat.Enabled = False
Me.btnundocat.Enabled = False
Me.a1.Enabled = False
Me.a1.Locked = True

Me.a4.Enabled = False
Me.a4.Locked = True

    DoCmd.GoToRecord , , acNext
   End If
    Exit Sub
handel:
    MsgBox "هذا الصنف موجود بالفعل يرجي التعديل او الرجوع "
     Me.btn3.Enabled = False
Me.btn1.Enabled = False
Me.btnsavecat.Enabled = True
Me.btnundocat.Enabled = True
Me.a1.Enabled = True
Me.a1.Locked = False

Me.a4.Enabled = True
Me.a4.Locked = False

End Sub




Private Sub btnundocat_Click()
On Error Resume Next
Me.btn3.Enabled = True
Me.btn1.Enabled = True
Me.btnsavecat.Enabled = False
Me.btnundocat.Enabled = False
Me.a1.Enabled = False
Me.a1.Locked = True

Me.a4.Enabled = False
Me.a4.Locked = True

Me.Undo



End Sub




























Private Sub Command247_Click()
On Error Resume Next
If MsgBox("هل تريد  حذف الصنف ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "هذا الصنف عليه حركات بيع او شراء فلا يمكن حذفه "
       End If
       
    
        
  


End Sub






Private Sub qty_Exit(Cancel As Integer)
On Error Resume Next
Me.txtMATNAME.SetFocus
End Sub



Private Sub Command273_Click()
DoCmd.Requery
End Sub

Private Sub Form_Error(DataErr As Integer, Response As Integer)
On Error Resume Next
If DataErr = 2237 Then
Response = acDataErrContinue
MsgBox "هذا الخيار غير موجود في القائمه الرجاء الاختيار من القائمه", vbCritical, "تنبيه"
End If
If DataErr = 2113 Then
Response = acDataErrContinue
MsgBox "ادخل التاريخ بشكل صحيح", vbCritical, "تنبيه"
End If
End Sub

Private Sub pr2_Exit(Cancel As Integer)
Me.txtMATNAME.SetFocus
End Sub

Private Sub sr1_AfterUpdate()
On Error Resume Next
DoCmd.Requery
End Sub

Private Sub txtMATNAME_AfterUpdate()
End Sub

Private Sub sr1_DblClick(Cancel As Integer)
DoCmd.OpenForm "d2"
End Sub

Private Sub sr2_AfterUpdate()
On Error Resume Next
DoCmd.Requery
End Sub

Private Sub sr2_DblClick(Cancel As Integer)
DoCmd.OpenForm "d2"
End Sub