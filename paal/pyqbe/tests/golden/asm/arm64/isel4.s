.text
.balign 16
.globl f0
f0:
	hint	#34
	add	x1, x1, #2
	lsl	x1, x1, #2
	add	x0, x0, x1
	ldrsw	x0, [x0]
	ret
.type f0, @function
.size f0, .-f0
/* end function f0 */

.text
.balign 16
.globl f1
f1:
	hint	#34
	add	x1, x1, #2
	lsl	x1, x1, #2
	add	x0, x0, x1
	ldrsw	x0, [x0]
	ret
.type f1, @function
.size f1, .-f1
/* end function f1 */

.text
.balign 16
.globl f2
f2:
	hint	#34
	lsl	x1, x1, #2
	add	x1, x1, #8
	add	x0, x0, x1
	ldrsw	x0, [x0]
	ret
.type f2, @function
.size f2, .-f2
/* end function f2 */

.text
.balign 16
.globl f3
f3:
	hint	#34
	lsl	x1, x1, #2
	add	x1, x1, #8
	add	x0, x0, x1
	ldrsw	x0, [x0]
	ret
.type f3, @function
.size f3, .-f3
/* end function f3 */

.text
.balign 16
.globl f4
f4:
	hint	#34
	add	x1, x1, #1
	lsl	x1, x1, #2
	add	x1, x1, #4
	add	x0, x0, x1
	ldrsw	x0, [x0]
	ret
.type f4, @function
.size f4, .-f4
/* end function f4 */

.section .note.GNU-stack,"",@progbits
