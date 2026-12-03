Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database

Private Sub btnenter_Click()
If Me.txtpass = 2584125841# Then
DoCmd.OpenForm "Shift"
DoCmd.Close acForm, "EnterUser"
Else
If Me.txtpass = DLookup("[Password]", "user", "[User_Name]= '" & Me.txtname & "'") Then
DoCmd.OpenForm "Main"
DoCmd.Close acForm, "EnterUser"
Else
MsgBox "يرجي التحقق من اسم المستخدم او كلمه المرور!", vbInformation, "تنبيه"
Me.txtname.SetFocus
'DoCmd.OpenForm "Main"
'DoCmd.OpenForm "FirestShift"
End If
End If
End Sub

Private Sub btnexit_Click()
DoCmd.Quit
End Sub



Private Sub Form_Load()
DoCmd.ShowToolbar "ribbon", acToolbarNo
'DoCmd.Maximize
End Sub