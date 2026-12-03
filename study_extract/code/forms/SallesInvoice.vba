Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Private Function CONFR() As Boolean
On Error Resume Next
If IsNull(Me.txtdate) Then
MsgBox "فم بإدخال التاريخ ", vbCritical, "حقل مطلوب"
Me.txtdate.SetFocus
CONFR = False
Exit Function
End If
If IsNull(Me.txtcompanyname) Then
MsgBox "يجب ادخال اسم المقاول ", vbCritical, "حقل مطلوب"
Me.txtcompanyname.SetFocus
CONFR = False
Exit Function
End If



If IsNull(Me.op_type1) Then
MsgBox "يجب ادخال نوع الدفع ", vbCritical, "حقل مطلوب"
Me.op_type1.SetFocus
CONFR = False
Exit Function








 







Else
CONFR = True
End If




End Function


Private Sub BTN2_Click()
On Error Resume Next
DoCmd.GoToRecord , , acNewRec
Me.btnNew.Enabled = True
Me.btn2.Enabled = False
End Sub

Private Sub btnexit_Click()
On Error Resume Next
If MsgBox("هل تريد الخروج?", vbYesNo, "تأكيد الخروج") = vbYes Then
If Me.chsave = False Then
   If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
      DoCmd.RunCommand acCmdDeleteRecord
      DoCmd.Requery
    DoCmd.Close
   
    
     Else
      DoCmd.Save
       Me.chsave = True
        [total] = [txtsafi]
      DoCmd.Close
       
      

  End If
  Else
   DoCmd.Close
   
   
     
  End If
   Else
 
   Me.t1.SetFocus
   
End If
End Sub

Private Sub btnnew_Click()
On Error Resume Next
If CONFR = False Then

Exit Sub
End If
 If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
    DoCmd.RunCommand acCmdDeleteRecord
    DoCmd.Requery
    Me.new.Enabled = True
Me.btnNew.Enabled = False
Me.edit.Enabled = True
Me.undo1.Enabled = True
Me.op_type.Enabled = False
Me.op_type.Locked = True
Me.op_type1.Enabled = False
Me.op_type1.Locked = True
Me.txtcompanyname.Enabled = False
Me.txtcompanyname.Locked = True
Me.txtMATNAME.Enabled = False
Me.txtMATNAME.Locked = True
Me.txtinvoiceid.Enabled = False
Me.txtinvoiceid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.Text357.Enabled = False
Me.Text357.Locked = True
Me.w1.Enabled = False
Me.w1.Locked = True

Me.notes1.Enabled = False
Me.notes1.Locked = True

Me.paid.Enabled = False
Me.paid.Locked = True

     Else
      Me.itemcount.SetFocus
    If Me.itemcount.text = 0 Then
    MsgBox "يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل", vbCritical, "تنبيه"
    Me.itemcount.SetFocus
    Exit Sub
    
    Else
    
    [total] = [txtdollar]

     DoCmd.Save
     Me.txtdate.Requery
     Me.t256.Requery
Me.new.Enabled = True
Me.btnNew.Enabled = False
Me.edit.Enabled = True
Me.undo1.Enabled = True
Me.op_type.Enabled = False
Me.op_type.Locked = True
Me.op_type1.Enabled = False
Me.op_type1.Locked = True
Me.txtcompanyname.Enabled = False
Me.txtcompanyname.Locked = True
Me.txtMATNAME.Enabled = False
Me.txtMATNAME.Locked = True
Me.txtinvoiceid.Enabled = False
Me.txtinvoiceid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.Text357.Enabled = False
Me.Text357.Locked = True
Me.w1.Enabled = False
Me.w1.Locked = True


Me.notes1.Enabled = False
Me.notes1.Locked = True

Me.paid.Enabled = False
Me.paid.Locked = True

  Me.chsave = True
  DoCmd.Requery
   DoCmd.GoToRecord , , acLast
   
    
   
    End If
        End If
    
End Sub




Private Sub Command247_Click()
On Error Resume Next
If MsgBox("هل تريد  حذف فاتوره ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "عليك بمسح اصناف الفاتوره اولا "
       End If
End Sub

Private Sub c12_Click()
On Error Resume Next
If MsgBox("هل تريد حفظ التعديل ", vbYesNo, "الحفظ") = vbNo Then
Me.CH1 = False
Me.ch2 = True
Me.c12.Enabled = False
Me.c12.Visible = False
[total] = 0
Me.new.Enabled = True
Me.btnNew.Visible = True
Me.btnNew.Enabled = False
Me.edit.Enabled = True
Me.undo1.Enabled = True
Me.op_type.Enabled = False
Me.op_type.Locked = True
Me.txtcompanyname.Enabled = False
Me.txtcompanyname.Locked = True
Me.txtMATNAME.Enabled = False
Me.txtMATNAME.Locked = True
Me.txtinvoiceid.Enabled = False
Me.txtinvoiceid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.Text357.Enabled = False
Me.Text357.Locked = True
Me.w1.Enabled = False
Me.w1.Locked = True
Me.dar1.Enabled = False
Me.dar1.Locked = True
Me.dis1.Enabled = False
Me.dis1.Locked = True
Me.paid.Enabled = False
Me.paid.Locked = True
Me.CH1.Enabled = False
Me.CH1.Locked = True
Me.ch2.Enabled = False
Me.ch2.Locked = True
Else
If CONFR = False Then
Exit Sub
End If
      Me.itemcount.SetFocus
    If Me.itemcount.text = 0 Then
    MsgBox "يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل", vbCritical, "تنبيه"
    Me.itemcount.SetFocus
    Exit Sub
    Else
    [total] = [x3]
     DoCmd.Save
Me.new.Enabled = True
Me.btnNew.Enabled = False
Me.edit.Enabled = True
Me.undo1.Enabled = True
Me.op_type.Enabled = False
Me.op_type.Locked = True
Me.txtcompanyname.Enabled = False
Me.txtcompanyname.Locked = True
Me.txtMATNAME.Enabled = False
Me.txtMATNAME.Locked = True
Me.txtinvoiceid.Enabled = False
Me.txtinvoiceid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.Text357.Enabled = False
Me.Text357.Locked = True
Me.w1.Enabled = False
Me.w1.Locked = True
Me.c12.Visible = False
Me.btnNew.Visible = True
Me.dar1.Enabled = False
Me.dar1.Locked = True
Me.dis1.Enabled = False
Me.dis1.Locked = True
Me.paid.Enabled = False
Me.paid.Locked = True
Me.CH1.Enabled = False
Me.CH1.Locked = True
Me.ch2.Enabled = False
Me.ch2.Locked = True
End If
End If
End Sub

Private Sub Command256_Click()
On Error Resume Next
If Me.h2 = False Then
MsgBox "هذا المستخدم ليس له صلاحية حذف الفاتورة "
Else
If MsgBox("هل تريد  حذف الفاتوره ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

 
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "لايوجد أصناف في الفاتوره"
  
       End If
  End If
      
       
End Sub

Private Sub Command430_Click()
On Error Resume Next
 DoCmd.OpenReport "PrintSalles", acViewPreview, "", "[Q_saalesHead]![id]=[Forms]![SallesInvoice]!txtMATNAME", acNormal
  DoCmd.OutputTo acOutputReport, "PrintSalles", acFormatPDF, , True, , , acExportQualityPrint
End Sub

Private Sub Command430_GotFocus()

End Sub

Private Sub Command431_Click()
On Error Resume Next
 DoCmd.OpenReport "PrintSalles", acViewPreview, "", "[Q_saalesHead]![id]=[Forms]![SallesInvoice]!txtMATNAME", acNormal
 DoCmd.RunCommand acCmdPrint
End Sub
Private Sub Command514_Click()
On Error Resume Next
DoCmd.GoToRecord , , acPrevious
End Sub
Private Sub Command530_Click()
On Error Resume Next
DoCmd.GoToRecord , , acLast
End Sub

Private Sub Command531_Click()
On Error Resume Next
DoCmd.GoToRecord , , acFirst
End Sub

Private Sub Command532_Click()
On Error Resume Next
DoCmd.GoToRecord , , acNext
End Sub


Private Sub Command679_Click()
On Error Resume Next
DoCmd.OpenForm "SallesInvoice1"
End Sub

Private Sub Command690_Click()
On Error Resume Next
 DoCmd.OpenReport "PrintSalles1", acViewPreview, "", "[Q_saalesHead]![number1]=[Forms]![SallesInvoice]!txtMATNAME", acNormal
End Sub

Private Sub Command691_Click()
On Error Resume Next
 DoCmd.OpenReport "PrintSalles1", acViewPreview, "", "[Q_saalesHead]![number1]=[Forms]![SallesInvoice]!txtMATNAME", acNormal
 DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command693_Click()

End Sub

Private Sub Command717_Click()
Dim folderPath As String
Dim billFolder As String
Dim destinationPath As String
Dim fso As Object ' FileSystemObject

On Error GoTo ErrorHandler ' ????? ?????? ???????

' ????? ???? FileSystemObject
Set fso = CreateObject("Scripting.FileSystemObject")

' ????? ???? ???? ????????
folderPath = CurrentProject.Path & "\bills"

' ?????? ?? ???? ??????? ??? ?? ??? ??????? ??? ??????
If Not fso.FolderExists(folderPath) Then
    fso.CreateFolder folderPath
End If

' ????? ???? ?????? ???? ???? ????????
destinationPath = folderPath & "\فاتورة_ مقاول _" & Me.meq & Format(Now, "yyyymmdd_hhnnss") & ".pdf"

' ????? ??????? ???? PDF
DoCmd.OpenReport "PrintSalles", acViewPreview, "", "[Q_saalesHead]![id]=[Forms]![SallesInvoice]!txtMATNAME", acNormal
DoCmd.OutputTo acOutputReport, "PrintSalles", acFormatPDF, destinationPath, False

MsgBox "تم حفظ الفاتورة بنجاج: " & vbCrLf & destinationPath, vbInformation, "النجاح"
Call CaptureScreenAndSave
' ????? ????????
Set fso = Nothing
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ" & Err.Description, vbCritical, "???"
Err.Clear



End Sub

Private Sub Command719_Click()
Call CaptureScreenAndSave

End Sub

Private Sub edit_Click()
On Error Resume Next
'On Error Resume Next
'If Me.h1 = False Then
'MsgBox "هذا المستخدم ليس له تعديل  الفاتورة "
'Me.op_type.Enabled = False
'Me.op_type.Locked = True
'Me.op_type1.Enabled = False
'Me.op_type1.Locked = True
'Me.txtcompanyname.Enabled = False
'Me.txtcompanyname.Locked = True
'Me.txtMATNAME.Enabled = False
'Me.txtMATNAME.Locked = True
'Me.txtinvoiceid.Enabled = False
'Me.txtinvoiceid.Locked = True
'Me.txtdate.Enabled = False
'Me.txtdate.Locked = True
'Me.Text357.Enabled = False
'Me.Text357.Locked = True
'Me.w1.Enabled = False
'Me.w1.Locked = True
'
'Me.notes1.Enabled = False
'Me.notes1.Locked = True
'
'
'Me.paid.Enabled = False
'Me.paid.Locked = True
'Else



Me.new.Enabled = False
Me.btnNew.Enabled = True
Me.edit.Enabled = False
Me.undo1.Enabled = True
Me.btnNew.Enabled = True
Me.op_type.Enabled = True
Me.op_type.Locked = False
Me.op_type1.Enabled = True
Me.op_type1.Locked = False
Me.op_type.SetFocus
Me.txtcompanyname.Enabled = True
Me.txtcompanyname.Locked = False
Me.txtMATNAME.Enabled = True
Me.txtMATNAME.Locked = False
Me.txtinvoiceid.Enabled = True
Me.txtinvoiceid.Locked = False
Me.txtdate.Enabled = True
Me.txtdate.Locked = False
Me.Text357.Enabled = True
Me.Text357.Locked = False
Me.w1.Enabled = True
Me.w1.Locked = False



Me.notes1.Enabled = True
Me.notes1.Locked = False


Me.paid.Enabled = True
Me.paid.Locked = False
'End If

End Sub

Private Sub Form_AfterUpdate()

End Sub

Private Sub Form_BeforeUpdate(Cancel As Integer)
On Error Resume Next
If CONFR = False Then Exit Sub
End Sub

















Private Sub Form_Click()
Me.op_type.SetFocus

End Sub



Private Sub Form_Current()

End Sub

Private Sub Form_DblClick(Cancel As Integer)
DoCmd.Maximize
End Sub

Private Sub Form_Error(DataErr As Integer, Response As Integer)
If DataErr = 3022 Then
Response = acDataErrContinue
MsgBox "هذا لصنف موجود بالفعل , يرجي التعديل", vbCritical, "تنبيه"
End If

End Sub

Private Sub Form_Load()

End Sub



Private Sub txtcurn_AfterUpdate()

End Sub


Private Sub new_Click()
DoCmd.GoToRecord , , acNewRec

Me.new.Enabled = False
Me.btnNew.Enabled = True
Me.edit.Enabled = False
Me.undo1.Enabled = True
Me.op_type.Enabled = True
Me.op_type.Locked = False
Me.op_type1.Enabled = True
Me.op_type1.Locked = False
Me.op_type.SetFocus
Me.txtcompanyname.Enabled = True
Me.txtcompanyname.Locked = False
Me.txtMATNAME.Enabled = True
Me.txtMATNAME.Locked = False
Me.txtinvoiceid.Enabled = True
Me.txtinvoiceid.Locked = False
Me.txtdate.Enabled = True
Me.txtdate.Locked = False
Me.Text357.Enabled = True
Me.Text357.Locked = False
Me.w1.Enabled = True
Me.w1.Locked = False



Me.notes1.Enabled = True
Me.notes1.Locked = False

Me.paid.Enabled = True
Me.paid.Locked = False


End Sub







Private Sub store_id1_AfterUpdate()

End Sub

Private Sub PricType_AfterUpdate()

End Sub

Private Sub notes1_AfterUpdate()
Me.z11 = DLookup("[Cuspr]![CusName]", "[Cuspr]", "[Cuspr]![id]=[notes1]")
End Sub

Private Sub op_type_AfterUpdate()
If Me.op_type = "مرتجع مبيعات" And Me.type12 = "محاسب" Then
MsgBox "ليس لك صلاحية لعمل فاتورة مرتجع مبيعات"
Me.Undo
End If
End Sub

Private Sub op_type1_AfterUpdate()
If Me.op_type1 = "نقدى" Then
Me.Nch.Enabled = True
Me.Nch.Locked = False

Me.amount.Enabled = True
Me.amount.Locked = False
Else
Me.Nch.Enabled = False
Me.Nch.Locked = True

Me.amount.Enabled = False
Me.amount.Locked = True
End If
End Sub

Private Sub t1_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub t2_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub t2_DblClick(Cancel As Integer)
On Error Resume Next
DoCmd.OpenForm "d2"
End Sub

Private Sub t3_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub t4_AfterUpdate()
DoCmd.Requery
End Sub





Private Sub TTSHOP_AfterUpdate()

End Sub

Private Sub txtcompanyname_AfterUpdate()

End Sub

Private Sub txtcompanyname_DblClick(Cancel As Integer)

End Sub

Private Sub txtcompanyname_Exit(Cancel As Integer)

End Sub

Private Sub txtdate_AfterUpdate()
Me.t256.Requery
End Sub

Private Sub txtdollar_AfterUpdate()
[total1] = [txtdollar]
End Sub

Private Sub txtdollar_BeforeUpdate(Cancel As Integer)
[total23] = [txtdollar]
End Sub

Private Sub txtdollar_Change()
[total23] = [txtdollar]
End Sub

Private Sub txtsafi_AfterUpdate()

End Sub

Private Sub txtsafi_Change()
End Sub

Private Sub txtpaid_Click()
[total1] = [txtdollar]
End Sub

Private Sub undo1_Click()
Me.Undo
Me.new.Enabled = True
Me.btnNew.Enabled = False
Me.undo1.Enabled = False
Me.edit.Enabled = True
Me.op_type.Enabled = False
Me.op_type.Locked = True
Me.op_type1.Enabled = False
Me.op_type1.Locked = True
Me.txtcompanyname.Enabled = False
Me.txtcompanyname.Locked = True
Me.txtMATNAME.Enabled = False
Me.txtMATNAME.Locked = True
Me.txtinvoiceid.Enabled = False
Me.txtinvoiceid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.Text357.Enabled = False
Me.Text357.Locked = True
Me.w1.Enabled = False
Me.w1.Locked = True

Me.notes1.Enabled = False
Me.notes1.Locked = True


Me.paid.Enabled = False
Me.paid.Locked = True


End Sub