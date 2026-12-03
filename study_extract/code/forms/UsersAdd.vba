Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Private Function CONFR() As Boolean
On Error Resume Next
If IsNull(Me.txtuser) Then
MsgBox "يجب ادخال اسم المستخدم ", vbCritical, "حقل مطلوب"
Me.txtuser.SetFocus
CONFR = False
Exit Function
End If

If IsNull(Me.txtpass) Then
MsgBox "يجب ادخال كلمه السر ", vbCritical, "حقل مطلوب"
Me.txtpass.SetFocus
CONFR = False
Exit Function






Else
CONFR = True
End If


End Function
Private Sub btnexit_Click()
On Error Resume Next
      DoCmd.Close
  
End Sub

Private Sub btnsavecat_Click()
On Error Resume Next
If CONFR = False Then Exit Sub
If IsNull(Me.txtuser) = False Then

On Error GoTo ahmed:
 DoCmd.Save
    Me.new.Enabled = True
Me.btnsavecat.Enabled = False
Me.btnundocat.Enabled = False
Me.edit.Enabled = True
Me.txtuser.Enabled = False
Me.txtuser.Locked = True
Me.txtpass.Enabled = False
Me.txtpass.Locked = True
Exit Sub
ahmed:
MsgBox "هذا المستخدم موجود بالفعل الرجاء التغير او الخروج"
Me.Undo

    
 

End If
End Sub



Private Sub btnundocat_Click()
On Error Resume Next
Me.new.Enabled = True
Me.btnsavecat.Enabled = False
Me.btnundocat.Enabled = False
Me.edit.Enabled = True
Me.txtuser.Enabled = False
Me.txtuser.Locked = True
Me.txtpass.Enabled = False
Me.txtpass.Locked = True
Me.Undo



End Sub

Private Sub Command50_Click()
On Error Resume Next
If MsgBox("هل تريد  حذف المستخدم ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
      On Error GoTo handel:
        If Me.txtuser = Me.txt2 Then
        MsgBox "هذا المستخدم يستخدم البرنامج حاليا الرجاء الدخول ب مستخدم أخر ثم قم بحذف المستخدم"
        DoCmd.CancelEvent
        Else
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
            End If
     Exit Sub
handel:
   MsgBox "تأكد من البيانات"
       End If
End Sub

Private Sub edit_Click()
On Error Resume Next
Me.new.Enabled = False
Me.edit.Enabled = False
Me.btnsavecat.Enabled = True
Me.btnundocat.Enabled = True
Me.txtuser.Enabled = True
Me.txtuser.Locked = False
Me.txtpass.Enabled = True
Me.txtpass.Locked = False
End Sub

Private Sub new_Click()
On Error Resume Next
Me.new.Enabled = False
Me.edit.Enabled = False
Me.btnsavecat.Enabled = True
Me.btnundocat.Enabled = True
Me.txtuser.Enabled = True
Me.txtuser.Locked = False
Me.txtpass.Enabled = True
Me.txtpass.Locked = False
DoCmd.GoToRecord , , acNewRec
End Sub

Private Sub showpass_Click()
On Error Resume Next
If showpass = True Then
Me.txtpass.InputMask = ""

Else
Me.txtpass.InputMask = "password"

End If

End Sub

Private Sub sr1_AfterUpdate()
DoCmd.Requery
End Sub