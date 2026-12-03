Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database

Private Sub a_AfterUpdate()
On Error Resume Next
Me.price = DLookup("[price2]", "pruduct", "[id]=" & [a])
Me.quantity.SetFocus
End Sub


Private Sub a_DblClick(Cancel As Integer)
'DoCmd.OpenForm "d2"
End Sub

Private Sub balance_Click()
Me.a.SetFocus
End Sub

Private Sub a_GotFocus()
Me.a.Requery
End Sub

Private Sub Form_BeforeUpdate(Cancel As Integer)
On Error Resume Next
If IsNull(Me.quantity) Then
MsgBox "يجب ادخال الكميه", vbCritical, "تنبيه"
Me.quantity.SetFocus
DoCmd.CancelEvent
Exit Sub
End If
On Error Resume Next
If Me.quantity <= 0 Then
MsgBox "يجب ادخال كميه اكبر من الصفر ", vbCritical, "تنبيه"
Me.quantity.SetFocus
DoCmd.CancelEvent
Exit Sub
End If
End Sub

Private Sub Form_Error(DataErr As Integer, Response As Integer)
On Error Resume Next
If DataErr = 3162 Then
Response = acDataErrContinue
MsgBox "عليك بالضغط علي زر ايشابط مرتين اعلي الكيبورد يسارا .... ثم قم  بادخال البيانات الأولية أولا..", vbCritical, "تنبيه"
End If

If DataErr = 3022 Then
Response = acDataErrContinue
MsgBox "هذا لصنف موجود بالفعل , يرجي التعديل", vbCritical, "تنبيه"
Me.a.SetFocus
End If
End Sub


Private Sub id_Click()
On Error Resume Next
If MsgBox("هل تريد  حذف الصنف ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   If Forms![SallesInvoice]![CH1] = False Then
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "البيانات فارغه"
    Else
            MsgBox "هذه الفاتوره تم ترحيلها فلا يمكن حذف أصناف منها حذفها"

       End If
        End If
End Sub

Private Sub notes1_AfterUpdate()
Me.z11 = DLookup("[Cuspr]![CusName]", "[Cuspr]", "[Cuspr]![id]=[notes1]")
End Sub

Private Sub price_AfterUpdate()
End Sub

Private Sub quantity_AfterUpdate()


End Sub

Private Sub Text333_Click()
On Error Resume Next
If MsgBox("هل تريد  حذف الصنف ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   If Forms![PurInvoice]![CH1] = False Then
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "البيانات فارغه"
    Else
            MsgBox "هذه الفاتوره تم ترحيلها فلا يمكن حذف أصناف منها "

       End If
        End If
End Sub