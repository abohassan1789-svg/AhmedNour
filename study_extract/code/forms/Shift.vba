Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Function ap_DisableSift()
On Error GoTo errdisableshift ' تعطيل مفتاح الشفت
Dim db As DAO.Database
Dim prop As DAO.Property
Const ConPropNotFound = 3270
Set db = CurrentDb()
db.Properties("AllowByPasskey") = False
Exit Function
errdisableshift:
If Err = ConPropNotFound Then
Set prop = db.CreateProperty("AllowByPasskey", _
dbBoolean, False)
db.Properties.Append prop
Resume Next
Else
MsgBox "عملية تعطيل مفتاح الدخول الى النظام لم تكتمل بنجاح"
Exit Function
End If
End Function

Function ap_EnableSift()
On Error GoTo errdisableshift ' اتاحة مفتاح الشفت
Dim db As DAO.Database
Dim prop As DAO.Property
Const ConPropNotFound = 3270
Set db = CurrentDb()
db.Properties("AllowByPasskey") = True
Exit Function
errdisableshift:
If Err = ConPropNotFound Then
Set prop = db.CreateProperty("AllowByPasskey", _
dbBoolean, True)
db.Properties.Append prop
Resume Next
Else
MsgBox "عملية تعطيل مفتاح الدخول الى النظام لم تكتمل بنجاح"
Exit Function
End If
End Function



Private Sub btnno_Click()
ap_DisableSift
MsgBox "تم تعطيل الشيفت"
DoCmd.Close acForm, "Shift"
DoCmd.Quit
End Sub

Private Sub btnyes_Click()
ap_EnableSift
MsgBox "تم تمكين الشيفت"
DoCmd.Close acForm, "Shift"
DoCmd.Quit
End Sub

Private Sub Command5_Click()
If Me.txtyes = 25841 Then
Me.btnyes.Visible = True
Me.btnno.Visible = True
End If

End Sub