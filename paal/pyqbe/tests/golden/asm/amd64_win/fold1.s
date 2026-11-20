.text
.balign 16
.globl f1
f1:
	endbr64
	movl $4294967295, %eax
	ret
/* end function f1 */

.text
.balign 16
.globl f2
f2:
	endbr64
	movl $4294967264, %eax
	ret
/* end function f2 */

.text
.balign 16
.globl f3
f3:
	endbr64
	movl $4294967291, %eax
	ret
/* end function f3 */

.text
.balign 16
.globl f4
f4:
	endbr64
	xorl %eax, %eax
	ret
/* end function f4 */

.text
.balign 16
.globl f5
f5:
	endbr64
	movl $1, %eax
	ret
/* end function f5 */

.text
.balign 16
.globl f6
f6:
	endbr64
	xorl %eax, %eax
	ret
/* end function f6 */

