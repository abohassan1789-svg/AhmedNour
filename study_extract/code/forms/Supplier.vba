Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Private Function CONFR() As Boolean
On Error Resume Next
If IsNull(Me.txtcus) Then
MsgBox "يجب ادخال اسم المورد ", vbCritical, "حقل مطلوب"
Me.txtcus.SetFocus
CONFR = False
Exit Function




Else
CONFR = True
End If


End Function

Private Sub aedit_Click()
On Error Resume Next
Me.btnsavecat.Enabled = False
Me.anew.Enabled = False
Me.btnundocat.Enabled = True
Me.aedit.Enabled = False
Me.aeditsave.Enabled = True
Me.id.Enabled = True
Me.id.Locked = False
Me.txtcus.Enabled = True
Me.txtcus.Locked = False
Me.txtmob.Enabled = True
Me.txtmob.Locked = False
Me.adress.Enabled = True
Me.adress.Locked = False
Me.balancef.Enabled = True
Me.balancef.Locked = False

End Sub

Private Sub aeditsave_Click()
  On Error Resume Next
 Me.aedit.Enabled = True
Me.aeditsave.Enabled = False
Me.anew.Enabled = True
Me.btnsavecat.Enabled = False
Me.btnundocat.Enabled = True
Me.update.Enabled = True
Me.id.Enabled = False
Me.id.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.txtmob.Enabled = False
Me.txtmob.Locked = True
Me.adress.Enabled = False
Me.adress.Locked = True
Me.balancef.Enabled = False
Me.balancef.Locked = True
DoCmd.Save







End Sub

Private Sub aexit1_Click()
On Error Resume Next
If MsgBox("هل تريد الخروج?", vbYesNo, "تأكيد الخروج") = vbYes Then
   If Me.Dirty = True Then
   
   If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
  Me.Undo
  
    DoCmd.Close
   
    
     Else
     If CONFR = False Then Exit Sub
      DoCmd.Save
      DoCmd.Close
       
      

  End If
  Else
   DoCmd.Close
   
   
     
  End If
   Else
 
   Me.sr1.SetFocus
   
End If
End Sub

Private Sub aexit2_Click()
On Error Resume Next
DoCmd.Close
End Sub

Private Sub anew_Click()
On Error Resume Next
Me.btnsavecat.Enabled = True
Me.anew.Enabled = False
Me.btnundocat.Enabled = True
Me.aedit.Enabled = False
Me.aeditsave.Enabled = False
Me.update.Enabled = False
Me.id.Enabled = True
Me.id.Locked = False
Me.txtcus.Enabled = True
Me.txtcus.Locked = False
Me.txtmob.Enabled = True
Me.txtmob.Locked = False
Me.adress.Enabled = True
Me.adress.Locked = False
Me.balancef.Enabled = True
Me.balancef.Locked = False

DoCmd.GoToRecord , , acNewRec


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
 
   Me.sr1.SetFocus
   
End If

End Sub

Private Sub balancef_Exit(Cancel As Integer)
On Error Resume Next
Me.txtcus.SetFocus
End Sub

Private Sub btnsavecat_Click()
 

  On Error GoTo handle:
If CONFR = False Then Exit Sub

   If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
    DoCmd.CancelEvent
    Me.Undo
     Me.txtcus.SetFocus
    
    Else
    Me.btnsavecat.Enabled = False
Me.anew.Enabled = True
Me.btnundocat.Enabled = False
Me.aedit.Enabled = True
Me.aeditsave.Enabled = False
Me.update.Enabled = False
Me.id.Enabled = False
Me.id.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.txtmob.Enabled = False
Me.txtmob.Locked = True
Me.adress.Enabled = False
Me.adress.Locked = True
Me.balancef.Enabled = False
Me.balancef.Locked = True



DoCmd.GoToRecord , , acNext
   


   End If
  Exit Sub
handle:
MsgBox "هذا المورد موجود من قبل أو رقم الموبايل مكرر"
  Me.btnsavecat.Enabled = True
Me.anew.Enabled = False
Me.txtcus.Enabled = True
Me.txtcus.Locked = False
Me.txtmob.Enabled = True
Me.txtmob.Locked = False
Me.aedit.Enabled = True
Me.update.Enabled = False
Me.aeditsave.Enabled = False
Me.id.Enabled = False
Me.id.Locked = True
Me.adress.Enabled = True
Me.adress.Locked = False
Me.balancef.Enabled = True
Me.balancef.Locked = False
Me.txtcus.SetFocus

End Sub




Private Sub btnundocat_Click()
On Error Resume Next
Me.Undo
Me.txtcus.SetFocus
    Me.btnsavecat.Enabled = False
Me.anew.Enabled = True
Me.btnundocat.Enabled = False
Me.aedit.Enabled = True
Me.aeditsave.Enabled = False
Me.id.Enabled = False
Me.update.Enabled = False
Me.id.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.txtmob.Enabled = False
Me.txtmob.Locked = True
Me.adress.Enabled = False
Me.adress.Locked = True
Me.balancef.Enabled = False
Me.balancef.Locked = True

End Sub
























Private Sub Command241_Click()

End Sub

Private Sub Command243_Click()
On Error Resume Next
DoCmd.Requery
End Sub

Private Sub Command447_Click()
On Error Resume Next
DoCmd.GoToRecord , , acLast
End Sub

Private Sub Command448_Click()
On Error Resume Next
DoCmd.GoToRecord , , acFirst
End Sub

Private Sub Command514_Click()
On Error Resume Next
DoCmd.GoToRecord , , acPrevious
End Sub

Private Sub Command515_Click()
On Error Resume Next
DoCmd.GoToRecord , , acNext
End Sub

Private Sub sr1_AfterUpdate()
On Error Resume Next
DoCmd.Requery
End Sub

Private Sub sr1_Change()

End Sub

Private Sub sr1_DblClick(Cancel As Integer)
DoCmd.OpenForm "d4"
End Sub

Private Sub sr2_AfterUpdate()
On Error Resume Next
DoCmd.Requery
End Sub

Private Sub update_Click()
DoCmd.Requery
On Error Resume Next

    Me.btnsavecat.Enabled = False
Me.anew.Enabled = True
Me.btnundocat.Enabled = False
Me.aedit.Enabled = True
Me.aeditsave.Enabled = False
Me.id.Enabled = False
Me.update.Enabled = False
Me.id.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.txtmob.Enabled = False
Me.txtmob.Locked = True
Me.adress.Enabled = False
Me.adress.Locked = True
Me.balancef.Enabled = False
Me.balancef.Locked = True
End Sub