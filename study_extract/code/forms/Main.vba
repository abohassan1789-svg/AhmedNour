Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False



Private Sub btncus_Click()
DoCmd.OpenForm "FCus"
End Sub





Private Sub btn1_Click()
DoCmd.OpenForm "FOFFICEPAID"
End Sub

Private Sub BTN2_Click()
DoCmd.OpenForm "FProduct"
End Sub

Private Sub btn3_Click()
DoCmd.OpenForm "AGAZAT"
End Sub

Private Sub btn4_Click()
DoCmd.OpenForm "UsersAdd"
End Sub

Private Sub btn5_Click()
DoCmd.OpenForm "Report1"
End Sub

Private Sub btn6_Click()
DoCmd.OpenForm "UsersAdd"
End Sub

Private Sub btnexit_Click()
On Error Resume Next
    Dim MyPath As String
   msgprint = MsgBox("سيتم عمل نسخة احتياطية للبرنامج .. هل انت متأكد من ذلك؟؟", vbInformation + vbMsgBoxRight + vbYesNo, " النسخ الاحتياطي للبرنامج ")
   If msgprint = vbYes Then
   GoTo yes:
Else
MsgBox "تم التراجع عن الامر الاخير...", vbInformation, "تنبيه"
     DoCmd.Quit
   End If
   Exit Sub
yes:

Run BackUp()
   MsgBox "تم عمل النسخة الاحتياطية بنجاح" & MyPath, vbInformation, "اتمام النسخ الاحتياطي"

     DoCmd.Quit
End Sub

Private Sub btnsup_Click()
DoCmd.OpenForm "Supplier"

End Sub

Private Sub Command516_Click()
DoCmd.OpenForm "FCatogery"
End Sub

Private Sub Command517_Click()
DoCmd.OpenForm "CatogoryShowEdit"
End Sub

Private Sub Command518_Click()
DoCmd.OpenForm "FUnit"
End Sub

Private Sub Command519_Click()
DoCmd.OpenForm "UnitShowEdit"

End Sub

Private Sub Command520_Click()
DoCmd.OpenForm "FProduct"

End Sub

Private Sub Command521_Click()
DoCmd.OpenForm "ProductShowEdit"
End Sub

Private Sub Command537_Click()
DoCmd.OpenForm "FPURCHASE"
End Sub

Private Sub Command538_Click()
DoCmd.OpenForm "PUR_Invoice_ser"
End Sub

Private Sub Command541_Click()
DoCmd.OpenForm "SallesInvoice"
End Sub

Private Sub Command542_Click()
DoCmd.OpenForm "Salles_Invoice_ser"
End Sub

Private Sub Command545_Click()
DoCmd.OpenForm "SanadSup"
End Sub

Private Sub Command546_Click()
DoCmd.OpenForm "SanadCus"
End Sub

Private Sub Command550_Click()
DoCmd.OpenForm "UsersAdd"
End Sub

Private Sub Command551_Click()
DoCmd.OpenForm "ShowAndEditUS"
End Sub

Private Sub Command567_Click()
DoCmd.OpenForm "FEXPENS"

End Sub

Private Sub Command568_Click()
DoCmd.OpenForm "ShOWEditEXP"
End Sub





Private Sub Command577_Click()
DoCmd.OpenForm "Reports"
End Sub

Private Sub Command580_Click()
DoCmd.OpenForm "Reports"
End Sub

Private Sub Command581_Click()
DoCmd.OpenForm "Reports"
End Sub

Private Sub Command599_Click()
DoCmd.OpenForm "RepBox"
End Sub

Private Sub Command603_Click()
DoCmd.OpenForm "FirestShift"
End Sub

Private Sub Command646_Click()
DoCmd.OpenForm "Enter_TAhwil"
End Sub

Private Sub Command651_Click()
DoCmd.OpenForm "FTypeExpense"
End Sub

Private Sub Command652_Click()
DoCmd.OpenForm "FEMp"
End Sub

Private Sub Command654_Click()
DoCmd.OpenForm "EmpEdait"
End Sub



Private Sub Command656_Click()
DoCmd.OpenForm "FTypeExpenseED"
End Sub

Private Sub Command657_Click()
DoCmd.OpenForm "QuantityStore2"
End Sub



Private Sub Command669_Click()
DoCmd.Maximize
End Sub

Private Sub Command670_Click()
DoCmd.Restore
End Sub



Private Sub Command672_Click()
DoCmd.OpenForm "curncy"
End Sub

Private Sub Command673_Click()
DoCmd.OpenForm "FMos"
End Sub

Private Sub Command674_Click()
DoCmd.OpenForm "SanadMos"
End Sub

Private Sub Command675_Click()
DoCmd.OpenForm "AccMUS"
End Sub

Private Sub Command677_Click()
DoCmd.OpenForm "INVIntory"
End Sub

Private Sub Command702_Click()
DoCmd.OpenForm "ProjectData"
End Sub

Private Sub Command703_Click()
DoCmd.OpenForm "TodayMAng"
End Sub

Private Sub Command704_Click()
DoCmd.OpenForm "taSHGILAT2"
End Sub

Private Sub Command705_Click()
DoCmd.OpenForm "taSHGILAT3"
End Sub

Private Sub Command718_Click()
DoCmd.OpenForm "FStore"
End Sub

Private Sub Command725_Click()
DoCmd.OpenForm "3maliat"
End Sub

Private Sub Command726_Click()
DoCmd.OpenForm "3maliat-taft"
End Sub

Private Sub Command728_Click()
DoCmd.OpenForm "FAmrEsnad"
End Sub

Private Sub Command730_Click()
DoCmd.OpenForm "Fgadwel"
End Sub

Private Sub Command731_Click()
DoCmd.OpenForm "FmoadalADAA"
End Sub

Private Sub Command734_Click()
DoCmd.OpenForm "FDTA"
End Sub

Private Sub Command740_Click()
DoCmd.OpenForm "INVIntory"
End Sub

Private Sub Command746_Click()
DoCmd.OpenForm "taSHGILAT2"
End Sub

Private Sub Command747_Click()
DoCmd.OpenForm "taSHGILAT3"
End Sub

Private Sub Command749_Click()
DoCmd.OpenForm "FEiradat"
End Sub

Private Sub Command754_Click()
DoCmd.OpenForm "Fquality"
End Sub

Private Sub Command755_Click()
DoCmd.OpenForm "Enter_TAhwil"
End Sub

Private Sub Command756_Click()
DoCmd.OpenForm "QuantityStore1"
End Sub

Private Sub Command757_Click()
DoCmd.OpenForm "FEMp"
End Sub

Private Sub Command760_Click()
DoCmd.OpenForm "FMos"
End Sub

Private Sub Command762_Click()
DoCmd.OpenForm "SanadMus"
End Sub

Private Sub Command763_Click()
DoCmd.OpenForm "Reports"
End Sub

Private Sub Command765_Click()
DoCmd.OpenForm "FKhazina"
End Sub

Private Sub Command767_Click()
DoCmd.OpenForm "FtahwilKazin"
End Sub

Private Sub Command769_Click()
DoCmd.OpenForm "RepBox23"
End Sub

Private Sub Command770_Click()
DoCmd.OpenForm "FirestShift"
End Sub

Private Sub Command773_Click()
DoCmd.OpenForm "FKhazina3ho"
End Sub

Private Sub Command774_Click()
DoCmd.OpenForm "Enter_TAhwil"
End Sub

Private Sub Command775_Click()
DoCmd.OpenForm "FKhazina3ho"
End Sub

Private Sub Command776_Click()
DoCmd.OpenForm "F3arbon"
End Sub

Private Sub Command784_Click()
DoCmd.OpenForm "rateb"
End Sub

Private Sub Command785_Click()
DoCmd.OpenForm "FMasrofat1"
End Sub

Private Sub Command786_Click()
DoCmd.OpenForm "FMasrofat2"
End Sub

Private Sub Command790_Click()
DoCmd.OpenForm "FCus"
End Sub

Private Sub Command791_Click()
DoCmd.OpenForm "F3omal"
End Sub

Private Sub Command792_Click()
DoCmd.OpenForm "main3"
End Sub

Private Sub Command793_Click()
DoCmd.OpenForm "FACnvoice"
End Sub

Private Sub Command794_Click()
DoCmd.OpenForm "MONInvoice"
End Sub

Private Sub Command795_Click()
DoCmd.OpenForm "SanadSup"
End Sub

Private Sub Command796_Click()
DoCmd.OpenForm "Usersadd"
End Sub

Private Sub Command797_Click()
DoCmd.OpenForm "SallesInvoice"
End Sub

Private Sub Command798_Click()
DoCmd.OpenForm "F3HODA"
End Sub

Private Sub Command798_GotFocus()

End Sub

Private Sub Command798_KeyPress(KeyAscii As Integer)

End Sub

Private Sub Command799_Click()
DoCmd.OpenForm "Reports"
End Sub

Private Sub Command823_Click()
On Error Resume Next
DoCmd.OpenReport "q-store1", acViewPreview
 DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command825_Click()
DoCmd.OpenForm "TAKAInvoice"
End Sub

Private Sub Command236_Click()
Me.w1.Requery
End Sub

Private Sub Command826_Click()
On Error Resume Next
DoCmd.OpenForm "F5iab1"
End Sub

Private Sub Command827_Click()
On Error Resume Next
DoCmd.OpenReport "q-store", acViewPreview
 DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command828_Click()
DoCmd.OpenForm "FOFFICEHIS"
End Sub

Private Sub Command829_Click()
DoCmd.OpenForm "FSIANA"
End Sub

Private Sub Command830_Click()
DoCmd.OpenForm "FCAPdis"
End Sub

Private Sub Command831_Click()
DoCmd.OpenForm "SanadCUS"
End Sub

Private Sub Command832_Click()
DoCmd.OpenForm "SCREENNAIN"
End Sub

Private Sub Command833_Click()
DoCmd.OpenForm "UsersAdd"
End Sub

Private Sub Command834_Click()
DoCmd.OpenForm "TALEFInvoice"
End Sub

Private Sub Command835_Click()
DoCmd.OpenForm "Serial Number"
End Sub

Private Sub Command837_Click()
DoCmd.OpenForm "PurInvoice1"
End Sub

Private Sub Command838_Click()
DoCmd.OpenForm "FACnvoice1"
End Sub

Private Sub Command839_Click()
DoCmd.OpenForm "FACnvoice3"
End Sub

Private Sub Command840_Click()
DoCmd.OpenForm "FACFIAT"
End Sub

Private Sub Command842_Click()
On Error Resume Next
     DoCmd.Quit
End Sub

Private Sub Command845_Click()
On Error Resume Next
    Dim MyPath As String
   msgprint = MsgBox("سيتم عمل نسخة احتياطية للبرنامج .. هل انت متأكد من ذلك؟؟", vbInformation + vbMsgBoxRight + vbYesNo, " النسخ الاحتياطي للبرنامج ")
   If msgprint = vbYes Then
   GoTo yes:
Else
MsgBox "تم التراجع عن الامر الاخير...", vbInformation, "تنبيه"
     DoCmd.Quit
   End If
   Exit Sub
yes:

Run BackUp()
   MsgBox "تم عمل النسخة الاحتياطية بنجاح" & MyPath, vbInformation, "اتمام النسخ الاحتياطي"

     DoCmd.Quit
End Sub

Private Sub Command847_Click()
DoCmd.OpenForm "SallesInvoice1"
End Sub

Private Sub Command848_Click()
DoCmd.OpenForm "FMORTABAT"
End Sub

Private Sub Command849_Click()
DoCmd.OpenForm "rateb"
End Sub

Private Sub Command850_Click()
'DoCmd.OpenForm "PurInvoice1"
End Sub

Private Sub Command851_Click()
DoCmd.OpenForm "FOverTime"
End Sub

Private Sub Command852_Click()
On Error Resume Next
 DoCmd.OpenReport "q-store", acViewPreview
 DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command855_Click()
DoCmd.OpenForm "FACFIAT"
End Sub

Private Sub Command856_Click()
DoCmd.OpenForm "SanadWERCH"
End Sub

Private Sub Command857_Click()
DoCmd.OpenForm "FHISSAB3"
End Sub

Private Sub Command858_Click()
DoCmd.OpenForm "FHISSAB5"
End Sub

Private Sub Command859_Click()
DoCmd.OpenForm "FHISSAB2"
End Sub

Private Sub Command860_Click()
DoCmd.OpenForm "FHISSAB1"
End Sub

Private Sub Command861_Click()
DoCmd.OpenForm "FHISSAB4"
End Sub

Private Sub Command862_Click()
DoCmd.OpenForm "FHISSAB6"
End Sub

Private Sub Command863_Click()
DoCmd.OpenForm "FHISSAB7"
End Sub

Private Sub Command864_Click()
DoCmd.OpenForm "FHISSAB8"
End Sub

Private Sub Command865_Click()
DoCmd.OpenForm "d2"
End Sub

Private Sub Command866_Click()
DoCmd.OpenForm "SCREENNAIN"
End Sub

Private Sub Command868_Click()
DoCmd.OpenForm "F3hodaEDIT"
End Sub

Private Sub Command869_Click()
DoCmd.OpenForm "QuantityStore2"
End Sub

Private Sub Command872_Click()
DoCmd.OpenForm "FCAREST"
End Sub

Private Sub Command873_Click()
DoCmd.OpenForm "F5iab"
End Sub

Private Sub Command874_Click()
DoCmd.OpenForm "FVISIT1"
End Sub

Private Sub Command875_Click()
DoCmd.OpenForm "FSolf"
End Sub

Private Sub Command876_Click()
DoCmd.OpenForm "FMO3amil2"
End Sub

Private Sub Command877_Click()
DoCmd.OpenForm "VISIT"
End Sub

Private Sub Command878_Click()
DoCmd.OpenForm "FtasdidS"
End Sub

Private Sub Command879_Click()
On Error Resume Next
DoCmd.OpenForm "SallesInvoice"
End Sub

Private Sub Command881_Click()
DoCmd.OpenForm "FMO3amil"
End Sub

Private Sub Command882_Click()
DoCmd.OpenForm "FDiscount"
End Sub

Private Sub Command884_Click()
DoCmd.OpenForm "FCASHAW"
End Sub

Private Sub Command885_Click()
DoCmd.OpenForm "FMokhalfat"
End Sub

Private Sub Command886_Click()
On Error Resume Next
DoCmd.OpenForm "PurInvoice"
End Sub

Private Sub Command887_Click()
DoCmd.OpenForm "FEnthaa"
End Sub

Private Sub Command888_Click()
DoCmd.OpenForm "UsersAdd"
End Sub

Private Sub Command889_Click()
DoCmd.OpenForm "FFinasial"
End Sub

Private Sub Command890_Click()
DoCmd.OpenForm "F3hodaEDIT"
End Sub

Private Sub Command892_Click()
On Error Resume Next
DoCmd.OpenForm "Fagent"
End Sub

Private Sub Command894_Click()
On Error Resume Next
DoCmd.OpenForm "SanadSup"
End Sub

Private Sub Command895_Click()
On Error Resume Next
DoCmd.OpenReport "ReportEnt3amel", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command896_Click()
On Error Resume Next
DoCmd.OpenReport "ReportEnhaaTaash", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command897_Click()
On Error Resume Next
DoCmd.OpenReport "ReportEntEqama", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command898_Click()
On Error Resume Next
DoCmd.OpenReport "ReportEntGawaz", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command899_Click()
On Error Resume Next
DoCmd.OpenReport "ReportEnttaamin", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command902_Click()
DoCmd.OpenForm "FProductMos"
End Sub

Private Sub Command903_Click()
DoCmd.OpenForm "Fcus"
End Sub

Private Sub Command904_Click()
DoCmd.OpenForm "Fsub"
End Sub

Private Sub Command905_Click()
DoCmd.OpenForm "mand"
End Sub

Private Sub Command906_Click()
DoCmd.OpenForm "Reports"
End Sub

Private Sub Command907_Click()
DoCmd.OpenForm "FEDIT"
End Sub

Private Sub Command910_Click()
DoCmd.OpenForm "SanadSup"
End Sub

Private Sub Command911_Click()
DoCmd.OpenForm "Fproject"
End Sub

Private Sub Command913_Click()
DoCmd.OpenForm "FunitProj"
End Sub

Private Sub Command914_Click()
DoCmd.OpenForm "FCUSADD"
End Sub

Private Sub Command915_Click()
DoCmd.OpenForm "FSandAgent"
End Sub

Private Sub Command916_Click()
DoCmd.OpenForm "UsersAdd"
End Sub

Private Sub Command917_Click()
On Error Resume Next
MsgBox "تم الخروج بدون ضغط وإصلاح قاعدة البيانات"
Application.SetOption "Auto compact", False
DoCmd.Quit
End Sub

Private Sub Command918_Click()
DoCmd.OpenForm "FaccountEmp"
End Sub

Private Sub Command919_Click()
DoCmd.OpenForm "Fworker"
End Sub

Private Sub Command920_Click()
On Error Resume Next
If MsgBox("هل تريد ضغط قاعدة البيانات ", vbYesNo, "تحذير") = vbNo Then
MsgBox "تم الخروج بدون ضغط وإصلاح قاعدة البيانات"
Application.SetOption "Auto compact", False
DoCmd.Quit
Else
MsgBox "تم الخروج وضغط وإصلاح قاعدة البيانات"
Application.SetOption "Auto compact", True
DoCmd.Quit
End If
End Sub

Private Sub Command921_Click()
DoCmd.OpenForm "FPaidENG"
End Sub

Private Sub Command924_Click()
DoCmd.OpenForm "Main1"
End Sub

Private Sub Command926_Click()
DoCmd.OpenForm "Fcus"
End Sub

Private Sub Detail_Click()
End Sub

Private Sub Form_Close()
On Error Resume Next
    Dim MyPath As String
   msgprint = MsgBox("سيتم عمل نسخة احتياطية للبرنامج .. هل انت متأكد من ذلك؟؟", vbInformation + vbMsgBoxRight + vbYesNo, " النسخ الاحتياطي للبرنامج ")
   If msgprint = vbYes Then
   GoTo yes:
Else
MsgBox "تم التراجع عن الامر الاخير...", vbInformation, "تنبيه"
     DoCmd.Quit
   End If
   Exit Sub
yes:

Run BackUp()
   MsgBox "تم عمل النسخة الاحتياطية بنجاح" & MyPath, vbInformation, "اتمام النسخ الاحتياطي"

     DoCmd.Quit
End Sub

Private Sub Form_Load()
On Error Resume Next
If [t1] = 0 Then
Me.Command911.Enabled = False
Else
Me.Command911.Enabled = True
End If

If [t2] = 0 Then
Me.Command913.Enabled = False
Else
Me.Command913.Enabled = True
End If

If [t3] = 0 Then
Me.btn2.Enabled = False
Else
Me.btn2.Enabled = True
End If

If [t4] = 0 Then
Me.Command902.Enabled = False
Else
Me.Command902.Enabled = True
End If

If [t5] = 0 Then
Me.Command903.Enabled = False
Else
Me.Command903.Enabled = True
End If

If [t6] = 0 Then
Me.Command904.Enabled = False
Else
Me.Command904.Enabled = True
End If

If [t7] = 0 Then
Me.Command910.Enabled = False
Else
Me.Command910.Enabled = True
End If

If [t8] = 0 Then
Me.Command892.Enabled = False
Else
Me.Command892.Enabled = True
End If

If [T9] = 0 Then
Me.Command886.Enabled = False
Else
Me.Command886.Enabled = True
End If

If [t10] = 0 Then
Me.Command889.Enabled = False
Else
Me.Command889.Enabled = True
End If

If [t11] = 0 Then
Me.Command879.Enabled = False
Else
Me.Command879.Enabled = True
End If

If [t12] = 0 Then
Me.Command914.Enabled = False
Else
Me.Command914.Enabled = True
End If

If [t13] = 0 Then
Me.Command915.Enabled = False
Else
Me.Command915.Enabled = True
End If

If [t14] = 0 Then
Me.Command894.Enabled = False
Else
Me.Command894.Enabled = True
End If

If [t15] = 0 Then
Me.Command906.Enabled = False
Else
Me.Command906.Enabled = True
End If

If [t16] = 0 Then
Me.Command876.Enabled = False
Else
Me.Command876.Enabled = True
End If

If [t17] = 0 Then
Me.Command881.Enabled = False
Else
Me.Command881.Enabled = True
End If

If [t18] = 0 Then
Me.Command884.Enabled = False
Else
Me.Command884.Enabled = True
End If



If [t19] = 0 Then
Me.Command916.Enabled = False
Else
Me.Command916.Enabled = True
End If




End Sub

Private Sub Form_Open(Cancel As Integer)

End Sub

Private Sub Form_Timer()
time.Value = Format(Now(), "HH:MM:SS AM/PM")
End Sub