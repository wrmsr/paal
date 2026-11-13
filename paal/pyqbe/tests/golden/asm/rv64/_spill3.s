.text
.balign 16
test:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t2, 0
	li t1, 0
	li t0, 0
.L1:
	mv t3, t1
	mv t1, t0
	addw t0, t0, t3
	addw t1, t1, t2
	addw t2, t3, t2
	j .L1
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
